# Running the plant warehouse and comparing its policies

This tutorial takes the finished-goods warehouse of a production plant from a configuration to a compared experiment. You will run the reference plant with its built-in demand and the named reference policies, read what the demand generator reports, replace one policy with a policy of your own, replay the demand of one run in another, and run replications of three retrieval policies to compare their KPIs with a baseline. The code excerpts are slices of two scripts that you copy first, [`plant_reference.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_reference.py) and [`plant_user_policy.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_user_policy.py); the project files of the last step are written out in full. For a whole plant run in one short script first, with its policies by name and a recording that Studio opens, copy [`plant_mini.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_mini.py), the guide's [first plant](../guides/plant.md#a-first-plant); step 9 explains the recording.

The plant model is a first version of a benchmark and its APIs are unstable. The tutorial says where it is known to fail or has not been tested, in the steps where you will meet it and in the last one. A code such as `W88` is a row of the design's decision table (`specs/2026-12-02-warehouse-design.md`, section 4) and one such as `F-20` a rule of the companion specification (`specs/2026-12-02-plant-warehouse-model.md`); the [guide](../guides/plant.md) gives each in words where it matters, and the tutorial does not depend on them.

See also: [The plant warehouse model](../guides/plant.md) (every rule, KPI and known limit) · [Decision slots](../guides/decisions.md) · [Experiments](../guides/experiments.md) · [Plant examples](../examples/intralogistics.md#plant-reference) · [Intralogistics API](../api/intralogistics.md#plant-warehouse)

---

## 0. Before you start

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/). The plant is in Simulatte 0.19.0 and later, and 0.18.0 has none of it. Make a directory for the tutorial and work in it for every step; each command below is run from it.

```bash
mkdir plant-tutorial
cd plant-tutorial
uv init --bare --python 3.12
```

`--bare` writes `pyproject.toml` alone, with no starter files, as on the [installation page](../introduction/installation.md#windows). A plain `uv init` (current uv) also makes a `src` package, which `uv add` installs, and step 8's replications then stop until that package is tracked by Git or listed in `include` ([Experiments with a plant](../guides/plant.md#experiments-with-a-plant) gives the rule).

Current uv writes the interpreter it selects into `requires-python` (`>=3.15` with uv 0.13), and every `uv run` then warns that the interpreter in use does not satisfy it; `--python 3.12` writes `requires-python = ">=3.12"`, which is what Simulatte needs. If your project already has the wrong value, edit that line of `pyproject.toml`.

**From a release** (0.19.0 or later), install it into the project:

```bash
uv add "simulatte[studio]"
```

The `studio` extra holds the viewer that step 9 uses, and it belongs here and not later: an experiment records the installed runtime, the interpreter and every installed package with its version and files, in each replication, and adding or changing a package afterwards changes the identity of every replication. The same experiment file then runs all its replications again (`reused 0` instead of reusing the earlier results), and `simulatte replay` of a replication made before the change answers `Installed runtime changed after preparation` (the [experiments guide](../guides/experiments.md#replays) lists it).

**From a checkout** of the repository, before the release. This is a different route, with two traps, so read this note first.

> **Working from a checkout before 0.19.0.** The plant is in the checkout and not in any release on PyPI, and the checkout still reports its version as 0.18.0 (the version is changed when 0.19.0 is released), so `uv pip` will print `simulatte==0.18.0` for it: that is the right package. Install it into the project's environment without recording it in `pyproject.toml` (a path recorded there makes every managed run of step 8 fail), and tell uv once, in the shell you will use for the whole tutorial, never to sync the environment. Without that, any plain `uv run` in a project that depends on `simulatte` replaces your checkout with 0.18.0 from PyPI, and the scripts then stop with `ModuleNotFoundError: No module named 'simulatte.failures'`, which does not name the cause. With the variable set, every `uv run` in this tutorial works as written; without it, write `uv run --no-sync` for each. `<checkout>` is the path of your clone:
>
> ```bash
> uv venv
> uv pip install --editable "<checkout>[studio]"
> export UV_NO_SYNC=1
> ```

Copy the two scripts into the directory. From a checkout:

```bash
cp <checkout>/examples/plant_reference.py <checkout>/examples/plant_user_policy.py .
```

With a release, download them from the `examples/` directory of the [repository](https://github.com/dmezzogori/simulatte/tree/main/examples). Then run the first one, which takes a couple of seconds:

```bash
uv run python plant_reference.py
```

It prints about forty lines, and the rest of the tutorial reads them in pieces. The excerpts that follow are taken from the body of its `main()`, so a name that an excerpt uses (`config`, `report`, `plant`) is defined above it in the script. Some of the lines are the same on every machine and are shown exactly below. Others are computed from the orders that the generator drew, and **those orders are equal for a seed across the Python versions that were measured, on one platform, and not guaranteed to be equal on another platform** (a maths library can differ in the last place of a `log`, and then a stream differs from one order on): the numbers you see on the draws can differ from the ones printed here, and nothing is wrong when they do. Step 7 shows how to give two runs the same orders across machines.

### On Windows

The tutorial runs on Windows in PowerShell, with [uv](https://docs.astral.sh/uv/) installed as the [installation page](../introduction/installation.md#windows) describes. The `uv run ...` commands of every step are the same there; what differs is written below. A path accepts `/` or `\`.

```powershell
mkdir plant-tutorial
cd plant-tutorial
uv init --bare --python 3.12
uv add "simulatte[studio]"
Copy-Item <checkout>\examples\plant_reference.py, <checkout>\examples\plant_user_policy.py .
uv run python plant_reference.py
```

The checkout route differs in the variable only. Set it in the PowerShell window that you use for the whole tutorial:

```powershell
uv venv
uv pip install --editable "<checkout>[studio]"
$env:UV_NO_SYNC = "1"
```

In step 9 the multi-line `python -c` command is written with a here-string, whose closing `'@` starts a line:

```powershell
@'
from simulatte.execution.store import RunStore
with RunStore.open('.simulatte') as store:
    for item in store.replications('RUN_ID'):
        print(item['configuration'], item['index'], item['request_id'])
'@ | uv run python -
```

Step 9 also records a run directly and opens it with `uv run simulatte view plant.simtrace`, which is the same on Windows. The commands that step 10 gives for the benchmarks in `benchmarks/` run on POSIX only.

## 1. The plant and its configuration

SR-01 is the first reference scenario of the plant: one production line, a longitudinal block of racks with 24 slots, a dock with two staging areas and one vehicle in each of the three fleets (A from the lines into the racks, B from the racks into the staging areas, C from the staging areas into the trucks). A `PlantConfig` describes it completely: a frozen tree of `demand`, `production`, `docks`, `warehouse`, `network`, `fleets`, `energy` and `run`, with every count given by hand here. `config.write(path)` and `PlantConfig.read(path)` give its JSON form, which an experiment declares as an input file (step 8).

SR-01 is a functional scenario, small enough to check by hand, and not a real plant. Its staging areas are a grid of 3 rows by 11 columns, 33 positions, a truckload, whatever `Q` is (its orders of 6 pallets use two columns), while the rack follows the demand: the sizer computes it from the demand and the production lead. Its battery is inactive (`EnergyConfig(battery="inactive")`): the vehicles use no energy and never charge, although the network has parking areas and charging stations and Studio draws them. Of the plant examples only [`plant_realistic.py`](../examples/intralogistics.md#plant-realistic) has an active battery and charges; the others are SR-01.

What differs from the first plant example, `plant_warehouse.py`, is the demand. SR-01's five orders are no longer listed: they are drawn, from twelve SKUs in three classes, and this is the part of the configuration that says how. The excerpt stops at the end of the demand; the rest of `reference_plant`, from `production=` on, is SR-01's plant with every count given by hand.

```python
def reference_plant() -> PlantConfig:
    """SR-01's plant (every count given by hand) with orders drawn from automatic profiles.

    Twelve SKUs named "1" to "12" are ranked by share and split into classes A, B and C, by the shares of the classes in
    the SKU codes (0.2, 0.3 and 0.5) and in the pallets (0.5, 0.3 and 0.2). Four profiles are built over them, each SKU
    in one or two profiles; ``profile_seed`` is the seed of that construction. In simplified mode the concentration of
    each profile is calibrated so that 45 % of the orders hold one SKU. An order draws six pallets in total: the
    interarrival time is exponential with a mean of 600 s and the lead time is 1200 s, which is the production lead
    ``k``."""
    return PlantConfig(
        demand=DemandConfig(
            sku_count=12,
            Q=6,
            composition=Profiles(
                profile_count=4,
                profile_mode="automatic",
                code_shares={"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")},
                pallet_shares={"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")},
                profiles_per_sku_min=1,
                profiles_per_sku_max=2,
                profile_seed=9960710,
                concentration_mode="simplified",
                mono_sku_percentage=45,
            ),
            order_interarrival_time=Dist.exponential(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=600,
        ),
```

The SKUs are named `"1"` to `"12"`. Their codes are split 0.2, 0.3 and 0.5 between the classes A, B and C and their pallets 0.5, 0.3 and 0.2, so that two SKUs of class A carry half of the pallets and six SKUs of class C a fifth. Four **profiles** are constructed over them, each SKU in one or two of them. An order picks a profile and then splits its six pallets over the profile's SKUs, with a concentration that makes 45 % of the orders (`mono_sku_percentage`) hold a single SKU. Orders arrive with exponential gaps of mean 600 s, and the lead time of 1200 s is the production lead `k`. The guide's [built-in demand generator](../guides/plant.md#the-built-in-demand-generator) has the rules.

## 2. The demand: profiles, construction, calibration and the report

Nothing is constructed when the plant is built. `prepare_demand(config)` constructs the profiles and calibrates their concentrations once, and returns the configuration with them saved and a report of what it did. Every run, and every replication of an experiment, then uses the saved profiles and never builds them again.

If you edit the prepared configuration, the plant checks the edit against what was saved. A change of the profiles, of `Q`, of the mono-SKU target or of a parameter of the calibration makes the calibration stale: `build_plant` refuses it, naming D-48, and `prepare_demand` calibrates again. A change of a parameter the profiles were constructed under (`profile_seed`, the code or pallet shares, `class_share_ratio`, the number of SKUs or of profiles) makes the construction stale: `build_plant` and `prepare_demand` both refuse it, naming D-49, and you replace the saved `profiles`, `construction` and `calibration` of `demand.composition` with `None` before calling `prepare_demand` again, which constructs them anew. The guide's [automatic construction](../guides/plant.md#automatic-construction) lists what is checked and what is not.

```python
# The profiles are constructed and calibrated once. The result is a configuration with them saved (origin
# "computed"), and a report of what the construction and the calibration did.
prepared = prepare_demand(config)
report = prepared.report
config = prepared.config
construction, calibration = report.construction, report.calibration
assert construction is not None and calibration is not None
print(f"Profiles: {len(config.demand.composition.profiles)} constructed in {construction.attempts} attempt(s)")
print(
    f"Calibration: {calibration.mode} mode, target mono-SKU share {float(calibration.target):.3f}, "
    f"expected {float(calibration.expected_mono):.3f}"
)
print(f"Notices: {len(report.notices)}; warnings: {len(report.warnings)}")
expected = report.expected.class_shares
print("Expected class shares: " + ", ".join(f"{name} {expected[name]:.3f}" for name in "ABC"))
```

It prints the four lines below. The first three are the report's summary of the construction and the calibration, and the fourth gives the class shares that the profiles lead one to expect. The shares are the same on every machine, because the construction fits the shares of the SKUs to the targets that the configuration gives; the number of attempts, which draw the supports of the profiles, is not:

```text
Profiles: 4 constructed in 1 attempt(s)
Calibration: simplified mode, target mono-SKU share 0.450, expected 0.450
Notices: 0; warnings: 0
Expected class shares: A 0.500, B 0.300, C 0.200
```

`report.construction` holds the whole record (the classes and ranks of the SKUs, their target shares, the degrees, the seed `profile_seed`); `report.calibration` holds the calibration (`sigma`, the bases, the iterations of its search); `report.ranking` lists the SKUs by decreasing expected share, tied shares in master order; `report.notices` lists the overlaps of classes (a notice says that the smallest share of class A is not greater than the largest of class B, and nothing is corrected); and `report.warnings` lists the SKUs whose share an edit of the profiles made zero. A configuration that cannot be constructed, or a target that no concentration reaches, is refused before any order is drawn, with a `ConfigError` that names the rule: [the guide](../guides/plant.md#the-built-in-demand-generator) runs two examples.

The sizer reads the demand through the pallet shares of the saved profiles. `demand_shares(config)` computes them exactly, and `size` computes the counts and the production lead that a configuration leaves out. Here every count is given and the sizer is asked to compute them again as a check. When the sizer computes the warehouse, `warehouse.search_radius` is required (the script's configuration gives 0): it is how many modules around its estimate the sizer examines for `N_x` and `N_y`, as the guide's [Sizing](../guides/plant.md#sizing) says:

```python
# The sizer reads the demand through the pallet shares of the saved profiles.
shares = demand_shares(config)
assert shares is not None
counts = ("production.N_lines", "docks.N_docks", "warehouse.N_x", "warehouse.N_y", "fleets.N_A", "fleets.N_B")
base = config.with_overrides(dict.fromkeys((*counts, "fleets.N_C"), None))
sizing = size(DemandSummary.from_config(base, pallet_shares=shares), Targets.from_config(base), base)
assert sizing.ok and sizing.config is not None
same = all(sizing.config.get(path) == config.get(path) for path in (*counts, "fleets.N_C"))
print(f"Sizer: the counts it computes equal SR-01's: {same}")
```

```text
Sizer: the counts it computes equal SR-01's: True
```

## 3. A composer of your own

The profiles are the generator's own way of composing an order. A **composer** replaces them: an object with an `identity`, a `version` and a `compose` method, which receives the SKUs, `Q`, the order's number and issue time and the stream `demand.composition`, and returns the order's pallets by SKU. The configuration holds a `CustomComposer` record with its identity and version, and the composer itself goes to `builtin_demand(composer=...)`. This one composes orders of six pallets of one SKU, drawn uniformly. Save it as `composer.py`:

```python
# file: composer.py
from plant_reference import controller, reference_plant
from simulatte.environment import Environment
from simulatte.intralogistics.plant import (
    CustomComposer,
    DemandContext,
    build_plant,
    builtin_demand,
    plant_environment,
    prepare_demand,
)


class OneSkuPerOrder:
    """A composer: every order is the six pallets of one SKU, drawn uniformly from the stream it is given."""

    identity = "one-sku"
    version = "1"

    def compose(self, *, skus, Q, sequence, issue, parameters, rng):
        return [(skus[int(rng.random() * len(skus))], Q)]


def first_orders(config, composer=None, count=5):
    """The first orders of the built-in generator on the seed 7, without a plant."""
    demand = config.with_defaults().demand
    ids = tuple(record.id for record in demand.skus)
    context = DemandContext(ids, demand.Q, demand, float(config.production.k), Environment(seed=7))
    generator = builtin_demand(composer=composer)(context)
    return [generator.next_order() for _ in range(count)]


own = reference_plant().replace("demand.composition", CustomComposer("one-sku", "1", {}))
by_profiles = first_orders(prepare_demand(reference_plant()).config)
by_composer = first_orders(own, OneSkuPerOrder())
print("The first order, by the profiles and by the composer:", by_profiles[0].composition, by_composer[0].composition)
print("Same issue times:", [o.issue for o in by_profiles] == [o.issue for o in by_composer])
print("Same appointments:", [o.appointment for o in by_profiles] == [o.appointment for o in by_composer])

plant = build_plant(
    plant_environment(own), own, controller=controller(), demand=builtin_demand(composer=OneSkuPerOrder())
)
plant.run()
print("Orders of one SKU in the run:", all(len(order.composition) == 1 for order in plant.demand_trace.orders))
```

```bash
uv run python composer.py
```

```text
The first order, by the profiles and by the composer: (('1', 6),) (('2', 6),)
Same issue times: True
Same appointments: True
Orders of one SKU in the run: True
```

The two lines `Same ...: True` are the point: the arrival and truck-time draws have streams of their own, so replacing the composition moves none of them, and a comparison of two compositions is a comparison on the same arrivals. (The compositions on the first line come from the draws and can differ on another machine.) The last line says that the whole plant ran to its horizon on these orders.

## 4. Policies by name, and no defaults

A plant needs a policy for every slot: area assignment, storage and retrieval (the two helpers), the missions of fleets A and B and of fleet C, rest, charging when the battery is active, traffic and routing. The library selects none. `REFERENCE_POLICIES` is the registry of the named reference policies, 18 of them in 9 slots, each under its class name, and `plant_controller` builds a controller from names and objects. The reference set is a name for each slot SR-01 needs (SR-01's battery is inactive, so it needs no charging policy; a plant with an active battery names one, `charging="EnergyAware"` or `"ThresholdThenFull"`):

```python
REFERENCE_SET = {
    "area_assignment": "AssignAtRetrievalStart",
    "storage": "RandomNearestSlot",
    "retrieval": "FifoPallet",
    "missions_ab": "OldestRequestNearestVehicle",
    "missions_c": "ByAssignmentNearestVehicle",
    "rest": "NearestParking",
    "traffic": "WaitOnly",
    "routing": "ShortestDistanceRouter",
}
"""The reference set: one registry name for each slot SR-01 needs; charging is left out because its battery is
inactive. ``AssignAtRetrievalStart`` gives an order its staging area when its retrieval must start, so that its pallets
wait in the rack until then; SR-01 as the companion lists it names ``AssignAtRelease``, which gives the area at the
order's release."""


def controller(**slots: object) -> PlantController:
    """The controller of the reference set; a slot given here replaces its name, by another name or an object."""
    return plant_controller(**(REFERENCE_SET | slots))
```

A slot that is not given stays empty, and `build_plant` refuses the controller before it builds anything, listing what is missing (W7). The script shows it once, with `controller(rest=None)`:

```python
# No slot has a default: a controller that leaves one empty is refused before anything is built.
try:
    build_plant(plant_environment(config), config, controller=controller(rest=None), demand=builtin_demand())
except PreflightError as error:
    print(f"Without a rest policy: {error}")
```

```text
Without a rest policy: build_plant: the controller leaves the required slots empty: rest (F-20); nothing was built
```

Each name is a rule you can read in the guide's [registry table](../guides/plant.md#reference-policies): `AssignAtRetrievalStart` gives an order its staging area only when fleet B must start retrieving its pallets for them to be staged by the truck's appointment, by a nominal estimate, so that until then they wait in the rack (`AssignAtRelease`, the policy SR-01 lists, gives the area at the order's release), `FifoPallet` retrieves the pallet that entered the warehouse first, `RandomNearestSlot` stores a pallet in one of the nearest free slots at random (from the stream `policy.storage`), `OldestRequestNearestVehicle` serves the oldest open request with the nearest free vehicle, and `WaitOnly` is the reference traffic policy: a blocked vehicle waits. A name is built without parameters; `policy("charging", "ThresholdThenFull", threshold=0.3)` builds one with.

## 5. Running with KPIs

`plant_environment(config)` makes the environment (the configuration's seed and warm-up), `build_plant` builds the plant, `attach_kpis()` attaches the plant's collectors before the run, and `run()` goes to the horizon, 3600 s:

```python
env = plant_environment(config)
plant = build_plant(env, config, controller=controller(), demand=builtin_demand())
collectors = plant.attach_kpis()
try:
    plant.run()
    failure = "none"
except RunFailure as error:
    failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s"
kpis = collectors.plant.scalars()

orders = plant.orders()
done = [order for order in orders if order.completed]
print(f"Horizon {env.now:.0f} s; orders issued {len(orders)}, completed {len(done)}")
```

A run that fails raises a `RunFailure` of one kind (`deadlock`, `battery_depleted`, `invalid_decision` or `stalled`), which the script catches and reports as its last line. The KPIs are the plant's own, `coordinator/<name>`, over the window `[warm_up, warm_up + observation_duration)`. A first run prints, at the end:

```text
Horizon 3600 s; orders issued 5, completed 3
...
Order 1: loading end 2130.3 s, deadline 2478.0 s
Lateness of order 1: 0.0 s
A missions: 25 concluded, mean 27.1 s from confirmation
B missions: 24 concluded, mean 56.1 s from confirmation
C missions: 18 concluded, mean 41.8 s from confirmation
Demand trace: 5 orders, sha256:99395afec5c2f53c48c7f63e6e84db599c3d78c92a5fa680309a7d16404114ce
Failures: none
```

Five orders arrive in the hour and three of them are complete by its end, as in the hand-listed SR-01. That count is of the orders that `plant.orders()` lists. The KPI `coordinator/orders_due_completed` counts only the orders of the window whose *deadline* falls in it, so it can be smaller (in the hand-listed SR-01 of `plant_warehouse.py`: 2, against 3 completed orders), and `coordinator/orders_completed` counts every order completed in the window, 3 here: the guide's [first plant](../guides/plant.md#a-first-plant) shows the three counts of one run. The trace hash is the identity of the five orders, and is the hash of this machine's draws. Only `Failures: none` and the shape of the lines are the same everywhere.

**What the orders show against what the profiles expect.** The generator knows the shares its profiles lead one to expect, and `report.versus(observed)` sets them beside the shares of the orders that a run issued:

```python
# What the profiles lead one to expect, beside what the orders of this run show: five orders say little.
demand = config.with_defaults().demand
skus, classes = demand.skus, dict(construction.classes)
drawn = plant.demand_trace.orders
show(report.versus(observed_summary(drawn, skus, classes)), f"the {len(drawn)} orders of the run")

# The same comparison over orders drawn from the generator alone, which a run of an hour could not give.
ids = tuple(r.id for r in skus)
context = DemandContext(ids, demand.Q, demand, float(config.production.k), Environment(seed=1))
generator = builtin_demand()(context)
many = tuple(generator.next_order() for _ in range(2000))
show(report.versus(observed_summary(many, skus, classes)), f"{len(many)} orders drawn alone", every_sku=True)
```

`show` is a helper of the script that prints the rows of the report. The first comparison, over the five orders of the run, is noisy: on this machine class B holds 0.300 of the expected pallets and 0.033 of the observed ones, since five orders can miss a whole class. The second, over 2000 orders drawn from the generator alone, shows the profiles at work: on the machine of these figures, each SKU's share of the pallets and its presence in the orders is within a few hundredths of the expected one, and so are the class shares and the share of orders of one SKU (0.450 expected, 0.436 observed):

```text
Demand, expected against observed over 2000 orders drawn alone:
  SKU  1 (A): share 0.333 against 0.314, in 0.41 of the orders against 0.38
  SKU  2 (A): share 0.167 against 0.164, in 0.27 of the orders against 0.27
  ...
  class A: share 0.500 against 0.477
  class B: share 0.300 against 0.317
  class C: share 0.200 against 0.205
  orders of one SKU: 0.450 against 0.436
```

An hour of SR-01 shows that the pieces fit together and says little about a policy: step 8 runs three hours and ten replications.

## 6. Replacing one policy with your own

The second script runs the same plant and demand with one slot replaced. `LowestLevelPallet` is a retrieval policy: of the available pallets of a SKU, the one on the lowest level, ties by the time it entered the warehouse. It has a `choose(view, order, sku)` method that returns the pallets best first, and it reads the plant only through the view. The step has no command of its own: the next one runs the class inside `plant_user_policy.py`.



```python
class LowestLevelPallet:
    """Retrieval: the available pallets of a SKU, the one on the lowest level first, ties by warehouse entry time, then
    by creation order. It reads only the view: ``stock`` (the pallets a mission may take), ``level_height`` of a rack
    slot, ``entered_at`` and ``ordinal`` of a pallet. Every answer is a pallet of ``view.stock(sku)``, given once, which
    is what the plant checks; the first is the one its missions slot takes unless that mission is refused for a reason
    of its own (a held aisle or row), when it takes the next."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> list[Pallet]:
        def key(pallet: Pallet) -> tuple[float, float, int]:
            entered = view.entered_at(pallet)
            return (
                view.level_height(pallet.holder),
                float(pallet.created_at) if entered is None else entered,
                view.ordinal(pallet),
            )

        return sorted(view.stock(sku), key=key)
```

`view.stock(sku)` lists the pallets that a mission may take, `view.level_height(position)` is the height of a rack slot, `view.entered_at(pallet)` the time the pallet entered the warehouse (or `None`), and `view.ordinal(pallet)` its creation order, the last tie-break, because the text of an id sorts `pallet-10` before `pallet-2`. A policy may read the view's queries and the documented fields of what they return, such as `pallet.created_at`, and nothing else: not the environment, not another object's private attributes, not a realisation of the demand before its event ([What a policy may read](../guides/plant.md#what-a-slot-sees-plantview)). The plant checks every answer. A pallet that is not available, or that is given twice, fails the run with `invalid_decision` and a diagnosis that names the slot and the rule; it is never corrected. The policy replaces one name and the other slots keep theirs, `controller(retrieval=LowestLevelPallet())`; an object given for a slot is used as it is, and a reference policy object given for another slot is refused with a `TypeError`, and a name given for another slot with a `KeyError`, each naming the slot it belongs to.

## 7. Replaying the demand trace

A fair comparison gives both policies the same orders. Every run writes the orders it issued to a **demand trace**, `plant.demand_trace`, a canonical JSON Lines file whose SHA-256 is its identity, and a trace given back as the `demand` of another run makes that run issue exactly those orders and call no generator. The script's `run` builds a plant from a configuration, a controller and a demand, runs it and returns the demand trace, the KPIs and what ended the run:

```python
def run(
    config: PlantConfig, controller: PlantController, demand: DemandFactory | DemandTrace
) -> tuple[DemandTrace, dict[str, float], str]:
    """One run to the horizon: the demand trace of its orders, the plant's KPIs and what ended it."""
    plant = build_plant(plant_environment(config), config, controller=controller, demand=demand)
    collectors = plant.attach_kpis()
    try:
        plant.run()
        failure = "none"
    except RunFailure as error:
        failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s"
    return plant.demand_trace, collectors.plant.scalars(), failure
```

The first run uses the generator and writes its trace; the second replays it:

```python
with tempfile.TemporaryDirectory() as directory:
    first, kpis, failure = run(config, controller(), builtin_demand())
    written = Path(directory) / "demand-trace.jsonl"
    first.write(written)
    print(f"First run, FifoPallet, built-in demand: {len(first.orders)} orders, failures: {failure}")

    replayed, other, failure = run(config, controller(retrieval=LowestLevelPallet()), DemandTrace.read(written))
    print(f"Second run, LowestLevelPallet, the trace replayed: {len(replayed.orders)} orders, failures: {failure}")
print(f"Trace hash, first run:  {first.sha256}")
print(f"Trace hash, second run: {replayed.sha256}")
print(f"The two traces are equal: {first.sha256 == replayed.sha256}")
```

```bash
uv run python plant_user_policy.py
```

```text
SR-01, retrieval by FifoPallet and by LowestLevelPallet, one demand
First run, FifoPallet, built-in demand: 24 orders, failures: none
Second run, LowestLevelPallet, the trace replayed: 24 orders, failures: none
Trace hash, first run:  sha256:fdf8658fcc897912697cbf778ee396ee9f5c65f3a4eb5e9e5a1bbeee3904bf49
Trace hash, second run: sha256:fdf8658fcc897912697cbf778ee396ee9f5c65f3a4eb5e9e5a1bbeee3904bf49
The two traces are equal: True
KPI over the window                   FifoPallet   LowestLevel
orders due                                  17.0          17.0
due orders completed                        17.0          17.0
mean lateness (s)                           11.3          10.9
A missions                                 126.0         127.0
B missions                                 110.0         111.0
C missions                                 107.0         108.0
A mission time, mean (s)                    29.0          28.7
B mission time, mean (s)                    53.6          53.6
C mission time, mean (s)                    42.4          42.3
B loaded distance, mean (m)                 22.6          22.6
rack occupancy, mean (pallets)               8.4           8.4
```

The runs last three hours here: in the first hour of SR-01 the racks hold a pallet or two of each SKU and no retrieval policy has anything to choose. The two hashes are equal, which says that the second run's orders are the first's. The numbers of the table come from the orders of this machine (the counts and means differ on another), but what the table shows does not: a difference between the columns is the effect of the policy and of nothing in the demand. A trace recorded on one machine and replayed on another gives two runs identical demand, which a generator does not guarantee across platforms: it draws with the methods of Python's `random.Random`, and a maths library can differ in the last place of a `log` (step 10).

One run of each policy is one sample. The two columns differ in mean lateness by 0.4 s, which one run cannot tell from a difference due to chance. Step 8 repeats the comparison.

## 8. Replications with policy names as parameters

An experiment runs a model over several configurations, each with several replications, and reports intervals and paired differences. Replication *i* of every configuration uses the seed `base_seed + i`, the environment's seed, so the same replication draws the same demand in every configuration, and the comparison is paired by replication index. The model reads the plant's configuration from a declared input file and takes the retrieval policy's name as its parameter.

The input file holds the prepared configuration, with its profiles saved, for three hours. Save the script below as `make_plant_json.py` and run it:

```python
# file: make_plant_json.py
from plant_reference import reference_plant
from simulatte.intralogistics.plant import prepare_demand

config = prepare_demand(reference_plant()).config  # the profiles are constructed and saved once
config.replace("run.observation_duration", 10800).write("plant.json")  # three hours, no warm-up
print("plant.json written")
```

```bash
uv run python make_plant_json.py
```

It writes `plant.json`. The model, `model.py`, builds the plant of that file with the policy that `params.retrieval` names (the name of your own policy selects your own object), the built-in demand, and attaches the plant's KPIs; the warm-up and the horizon are declared on the decorator and equal those of the file:

```python
# file: model.py
from dataclasses import dataclass
from pathlib import Path

import simulatte
from plant_reference import controller
from plant_user_policy import LowestLevelPallet
from simulatte.intralogistics.plant import PlantConfig, build_plant, builtin_demand


@dataclass(frozen=True)
class Params:
    retrieval: str = "FifoPallet"  # a name of the registry, or "LowestLevelPallet", the policy of plant_user_policy.py


@simulatte.model(params=Params, horizon=10800.0, warmup=0.0, inputs=("plant.json",))
def build(env, layout, params):
    config = PlantConfig.read(Path(__file__).with_name("plant.json"))
    retrieval = LowestLevelPallet() if params.retrieval == "LowestLevelPallet" else params.retrieval
    plant = build_plant(env, config, controller=controller(retrieval=retrieval), demand=builtin_demand())
    plant.attach_kpis()
```

Replace the contents of `pyproject.toml` with the following. It lists the dependency and says which files the run captures: the child process of a replication imports only the project's snapshot and the runtime, so the two scripts, which `model.py` imports, must be in `include`.

```toml
# file: pyproject.toml
[project]
name = "plant-tutorial"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["simulatte[studio]"]

[tool.simulatte.bundle]
include = ["model.py", "plant_reference.py", "plant_user_policy.py"]
```

(From a checkout, `UV_NO_SYNC=1` of step 0 leaves your editable install in place; without it, a plain `uv run` in this project, which depends on `simulatte`, replaces it with the release on PyPI.) Then the experiment, `plant.experiment.json`: three configurations of the retrieval policy, `FifoPallet` as the baseline, ten replications each, and the KPIs to report:

```json
{
  "schema": 1,
  "name": "plant-retrieval",
  "model": "model.py:build",
  "replications": {"count": 10, "base_seed": 1},
  "configurations": {
    "explicit": [
      {"label": "FifoPallet", "parameters": {"retrieval": "FifoPallet"}},
      {"label": "NearestPallet", "parameters": {"retrieval": "NearestPallet"}},
      {"label": "LowestLevelPallet", "parameters": {"retrieval": "LowestLevelPallet"}}
    ]
  },
  "kpis": ["coordinator/orders_due_completed", "coordinator/lateness_mean", "coordinator/b_mission_time_mean"]
}
```

```bash
uv run simulatte experiment run plant.experiment.json
```

The 30 replications run on the local slots, which start up to four worker processes at a time (fewer on a machine with few cores; `--local-slots` sets the number), and take about twenty seconds on a workstation. It prints the run's id and a count of replications by configuration; copy the id, which is the second word of the first line:

```text
plant-retrieval 095b2a271ef50af2ae3eed0e0c92667a488ae81f3199bc299cf8e53e56f883f5 completed
configuration	pending	dispatched	succeeded	failed	lost	cancelled	reused
FifoPallet/base	0	0	10	0	0	0	0
NearestPallet/base	0	0	10	0	0	0	0
LowestLevelPallet/base	0	0	10	0	0	0	0
```

```bash
uv run simulatte experiment results RUN_ID --baseline "FifoPallet/base"
```

Write the id for `RUN_ID`. The labels of the configurations are the experiment's labels with `/base` (the layout label) after them. The command prints a header line with the experiment's name, the run id and its status, `plant-retrieval <run id> completed`, and then two tables: a pointwise interval for each configuration and KPI (`n` is the number of replications used), and the paired differences from the baseline, configuration minus `FifoPallet`. The first begins at `pointwise 95 % t intervals`:

```text
plant-retrieval <run id> completed
pointwise 95 % t intervals
configuration           kpi                                 succeeded    n     mean    half-width     lower    upper  state
----------------------  --------------------------------  -----------  ---  -------  ------------  --------  -------  -------
FifoPallet/base         coordinator/b_mission_time_mean            10   10  55.0456      0.578585  54.4671   55.6242  ok
FifoPallet/base         coordinator/lateness_mean                  10   10  11.7868     20.9765    -9.18969  32.7633  ok
FifoPallet/base         coordinator/orders_due_completed           10   10  13           2.43175   10.5683   15.4317  ok
NearestPallet/base      coordinator/b_mission_time_mean            10   10  54.4507      0.64558   53.8051   55.0963  ok
NearestPallet/base      coordinator/lateness_mean                  10   10  11.0439     20.0319    -8.98795  31.0758  ok
NearestPallet/base      coordinator/orders_due_completed           10   10  13           2.43175   10.5683   15.4317  ok
LowestLevelPallet/base  coordinator/b_mission_time_mean            10   10  54.8141      0.684636  54.1294   55.4987  ok
LowestLevelPallet/base  coordinator/lateness_mean                  10   10  10.7408     19.4065    -8.66568  30.1473  ok
LowestLevelPallet/base  coordinator/orders_due_completed           10   10  13           2.43175   10.5683   15.4317  ok
```

and the second follows it:

```text
paired differences, configuration - FifoPallet/base: pointwise 95 % t intervals
configuration           kpi                                 n       mean    half-width      lower       upper  state         missing    removed_by_failure
----------------------  --------------------------------  ---  ---------  ------------  ---------  ----------  ----------  ---------  --------------------
NearestPallet/base      coordinator/b_mission_time_mean    10  -0.594916      0.216948  -0.811864  -0.377968   ok                  0                     0
NearestPallet/base      coordinator/lateness_mean          10  -0.742917      1.02062   -1.76354    0.277703   ok                  0                     0
NearestPallet/base      coordinator/orders_due_completed   10   0             0          0          0          degenerate          0                     0
LowestLevelPallet/base  coordinator/b_mission_time_mean    10  -0.23159       0.204068  -0.435658  -0.0275215  ok                  0                     0
LowestLevelPallet/base  coordinator/lateness_mean          10  -1.04598       1.60526   -2.65124    0.559274   ok                  0                     0
LowestLevelPallet/base  coordinator/orders_due_completed   10   0             0          0          0          degenerate          0                     0
```

After the two tables come the hashes of each replication's demand trace by replication index, ended by the line `demand-trace.jsonl: the same in every configuration at each index`: the three policies faced the same orders at each index, which is what makes the pairs comparable (the guide's [Experiments with a plant](../guides/plant.md#experiments-with-a-plant) says how to check it and why a published comparison names those hashes).

(The numbers of this table are the ones of one machine and come from the drawn demand; yours differ, and so may the verdicts. The shapes do not: three configurations, three KPIs, ten pairs each. They were measured with the reference set's area assignment, `AssignAtRetrievalStart` with its margin of one more `T_B(q)` (W103).) A read of this table: the two other policies shorten the mean B mission by 0.6 s (nearest) and 0.2 s (lowest level) against FIFO, and both intervals exclude 0, the second barely; no policy changes the mean lateness beyond its interval (`lateness_mean` is a mean over the orders that completed, `max(0, loading_end - deadline)` for each, so a configuration or a difference can still have an interval that reaches below 0, as the paired table shows: the interval is on the replication means and is not clipped); and `orders_due_completed` is the same in every pair, so its difference is exactly 0 and the row is marked `degenerate` instead of given an interval. A mean over no observation (`lateness_mean` of a replication in which no order completed) is absent from that replication, and a count is 0 and never absent: the plant's `orders_due_completed` and the other counts of `PlantKPIs`, the fleets' `missions` and `charges` and their traffic counts (W81). The KPI names are those of the guide's [table of the KPIs](../guides/plant.md#the-kpis); list others under `"kpis"` in the experiment file.

**Read a replication that stood still before you average it.** A run that stops for good with no failure, a vehicle that waits behind another that nothing will move for instance, is not a failed replication and is averaged with the good ones. Three KPIs show it (`coordinator/traffic_wait_open_max`, `coordinator/time_since_last_mission` and the fleets' `stuck_waits`); the guide's [Failures](../guides/plant.md#failures) shows how to select such replications and exclude them (a long `time_since_last_mission` alone marks a lull of the demand, so the guide's filter reads it only while work is pending). The experiment file of step 8 lists three other KPIs, which the filter does not read: to use it on this experiment's replications, add to `"kpis"` the names it reads, `coordinator/traffic_wait_open_max`, `coordinator/time_since_last_mission`, `coordinator/orders_incomplete`, `coordinator/backlog_past_deadline`, `coordinator/yard_wait_open_count` and `fleet-A/stuck_waits`, `fleet-B/stuck_waits`, `fleet-C/stuck_waits`, or leave the list empty (the table is then long). A replication that does fail (`deadlock` and the other kinds) is listed apart with its kind and instant, never averaged and never replaced. With a failed replication, compare the policies through the paired rows: each pointwise row is over the replications that its configuration completed, so two of them can be over different replications (the results then say so under the first table), while a paired row is over the indices that both completed.

## 9. See a run

The replications of step 8 recorded their KPIs and a digest, not their events (the experiment's level is `kpi`), so there is nothing to watch in them yet. `simulatte replay` runs one replication again at `full` level, compares it with the original and keeps its trace, and `simulatte view` opens that trace in the viewer.

The replay takes the replication's **request id**, which is neither the run id nor the attempt id that `results` shows. Read it from the store, once the experiment has ended (one process owns the store at a time); `RUN_ID` is the one of step 8, and the three values on each line are the configuration, the replication index and the request id. The configuration prints as its index, 0, 1 or 2, in the order of the configurations in the experiment file (0 is `FifoPallet`, 1 `NearestPallet`, 2 `LowestLevelPallet`), not as its label:

```bash
uv run python -c "
from simulatte.execution.store import RunStore
with RunStore.open('.simulatte') as store:
    for item in store.replications('RUN_ID'):
        print(item['configuration'], item['index'], item['request_id'])
"
```

```bash
uv run simulatte replay REQUEST_ID
```

It reruns the replication, which takes a few seconds, and prints one line, `verified: replay <replay id> of <request id> attempt <attempt id> at <project>/.simulatte/results/<attempt id>`, with exit code 0: the replay reproduced the original's digest and KPIs. The trace is the file `run.simtrace` of that directory:

```bash
uv run simulatte view .simulatte/results/ATTEMPT_ID/run.simtrace
```

The viewer serves `127.0.0.1` until you stop it with Ctrl-C and opens your browser; `--no-browser` prints a one-use link instead, to paste into one. It draws the plant as a map, with its racks, staging areas, docks and trucks, the vehicles and the traffic waits, and a panel that lists them (the [Studio page](../development/studio.md) describes it). Without the `studio` extra the command stops with `Studio requires optional dependencies: pip install "simulatte[studio]"` (exit code 2), which is why step 0 installs it. From a checkout, whose package carries no built viewer, it stops with `Studio assets missing or stale. Run pnpm --dir studio build && uv run python studio/scripts/package_assets.py` (exit code 2); the release's wheel contains them.

A replay is not the only way to a trace. To record a run as it happens, attach a `TraceRecorder` to the plant's environment before the plant runs, and close the environment afterwards (the `with` block does it; the [guide to events and traces](../guides/events-and-traces.md#6-recording-a-trace) describes the recording). The guide's [first plant](../guides/plant.md#a-first-plant) shows the same three lines in `plant_mini.py`. The script below imports the configuration and the named policies of `plant_reference.py`, which is in the same directory:

```python
# file: record_plant.py
from plant_reference import controller, reference_plant
from simulatte import Trace, TraceRecorder
from simulatte.intralogistics.plant import build_plant, builtin_demand, plant_environment, prepare_demand

config = prepare_demand(reference_plant()).config
with plant_environment(config) as env:
    TraceRecorder(env, "plant.simtrace")
    plant = build_plant(env, config, controller=controller(), demand=builtin_demand())
    plant.run()
trace = Trace.open("plant.simtrace")
print(trace.level, trace.outcome, trace.verify())
```

```bash
uv run python record_plant.py
uv run simulatte view plant.simtrace
```

The first command writes `plant.simtrace` (about a megabyte, for the hour of SR-01) and prints `full completed True`: the recording is complete and its digest verifies. The second opens it as above.

## 10. What to trust, and what is known to fail

- **The demand is not portable across platforms, the trace is.** The orders of a seed were equal across CPython 3.12 to 3.15 and PyPy 3.12 on one platform (macOS arm64) and differed between macOS and Linux in 3 of 42 streams of 400 orders, from one order on. Compare policies on one trace or on one machine, and name the hashes of the traces of a result you publish (the results of step 8 list them).
- **`WaitOnly` is the reference traffic policy of SR-01 to SR-04 and a rate, not a guarantee.** With the named policies none of 450 runs of SR-01, SR-03A and SR-04 families failed (the seeds of an earlier investigation of the plant's aisles, not a sample), and none of 201 runs of SR-03A (whose four AB vehicles share a backbone) with a constant demand or of 200 under random demand, under `AssignAtRelease` and again under the reference set's `AssignAtRetrievalStart`. An earlier review measured about 1 run in 50 of SR-03A under random demand with the plant's own test policies, written before the reference policies existed, and that is not reproduced with the named ones; their rate is likely lower and a count of 0 in 200 does not show the failure absent. More vehicles through one gate fail more often, as the next item says.
- **Use `StandardTrafficPolicy` for larger fleets and for fleets that charge.** "Larger" is not a count of vehicles: it means the cases that were measured, all of them with `AssignAtRelease` for area assignment, before the reference set took `AssignAtRetrievalStart` (the commands below select it with `--area-assignment AssignAtRelease`; they were not run again with the new policy). Each is SR-04 (the load scenario of the companion specification, section 16.4; its configuration is `sr04_config()` of `simulatte.intralogistics.plant`) run for two days (`run.warm_up` 0, `run.observation_duration` 172800) with a drawn demand (`demand.order_lead_time` uniform between 7200 and 14400 s, and for the first case `demand.order_interarrival_time` exponential with a mean of 900 s) and changed by `config.with_overrides({...})` as outlined here; the exact definitions, which also draw each order's split of its pallets, are the entries `sr04x-drawn`, `sr04-shared` and `sr04-battery` of the table `FAMILIES` in `benchmarks/plant_deadlock_survey.py`, and the commands below are the reproducible form, not the outline: four vehicles in each fleet on six docks (`fleets.N_A`, `fleets.N_B` and `fleets.N_C` 4, `production.N_lines` 3, `docks.N_docks` 6, `network.parking_capacity.A`, `.B` and `.C` 4: `WaitOnly` failed 30 of 30 runs, the standard policy none); four AB vehicles sharing the aisles (`fleets.management_AB` set to `"shared"`: 4 of 30 against none); and a fleet with a battery (`energy.battery` `"active"`, `energy.E_max` 0.1, `energy.consumption_by_meter` 0.0001, `energy.charging_rate` 0.001, `energy.initial_charge` 1: 1 of 30 against none, a deadlock between a vehicle leaving its station to park and one leaving the parking area to charge, which also deadlocks at 123.1 s in SR-01 with two vehicles in fleet B and an active battery under `WaitOnly` and is resolved under the standard policy). Over the 943 runs of those and the other families, the standard policy failed none and `WaitOnly` 38. **The plant of this tutorial is not one of these cases**: SR-01 with one vehicle in each fleet, or with `fleets.N_B` 4, runs without failure under both policies, and so does SR-04 as given, where the two policies give the same run. To select the standard policy, name it, `controller(traffic="StandardTrafficPolicy")`; to compare the two in an experiment, give `Params` of step 8 a field `traffic: str = "WaitOnly"` and pass `traffic=params.traffic` to `controller(...)` in `model.py`, with `{"traffic": "StandardTrafficPolicy"}` in a configuration of the experiment file. The standard policy costs time where it acts (the 30 two-day runs of the larger fleets took a median of 506 s each). From a checkout, the survey that measured it reruns one family at a time (`--family sr04-shared` and `--family sr04-battery` are the other two; the swap's minimal case is `tests/intralogistics/plant/test_swap.py`), in about an hour on four processes for the first:

```bash
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr04x-drawn --area-assignment AssignAtRelease \
    --jobs 4 --out waitonly.jsonl
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr04x-drawn --area-assignment AssignAtRelease \
    --traffic standard --jobs 4 --out standard.jsonl
```

- **The reference policies are baselines.** The retrieval, storage and mission policies are plain rules with plain ties. `OldestRequestNearestVehicle` serves the oldest open request and reserves an aisle for the request that was passed over (W88), which in SR-01 under `AssignAtRelease` makes the production line wait about 77 % longer for a pick-up (the mean over 50 runs of an hour with different order spacings) (1529.3 s of the hour against 865.9 s; the plant reports it as the share of the window `coordinator/line-L1:pickup_wait_share`, 0.425 against 0.241, and over all lines as `coordinator/pickup_wait_share`) and completes 3.72 orders a run against 3.58; in SR-04 it changes no completed order. `StayInPlace` is not a named rest policy. `EnergyAware` by its name takes a reserve that `build_plant` derives from the plant's network (W97); with the class's default reserve of 0 it emptied batteries in 9 of the 1,000 random worlds that the policies were run in, and with the derived one in none.
- **`AssignAtRetrievalStart` holds more stock in the rack; its lateness rose with no margin, and no rise is established with the reference set's margin.** Its start is a nominal estimate of fleet B's work, not a bound, and with no margin an order often gets its area later than its retrieval needs; the reference set therefore starts each retrieval one more `T_B(q)` earlier (`margin_factor` 1, W103). Where trucks can be late, with no margin, the start raised lateness: in step 8's ten replications the means were 19.5, 16.9 and 16.8 s against 11.7, 10.0 and 10.2 s under `AssignAtRelease`. Step 7's three hours are one run of each policy, one sample that cannot tell a rise from chance: the mean lateness is 11.3 s with `FifoPallet` and 10.9 s with `LowestLevelPallet` under the reference set (with no margin it was 29.4 s and 13.0 s), against 6.6 s and 8.2 s under `AssignAtRelease` on the same orders. With the margin step 8 establishes no rise: 11.8, 11.0 and 10.7 s, and paired by replication with `AssignAtRelease` (the reference set minus `AssignAtRelease`, 95 % t) +0.08 s [-0.34, 0.51], +1.02 s [-1.19, 3.24] and +0.53 s [-1.14, 2.20] for `FifoPallet`, `NearestPallet` and `LowestLevelPallet`, only 3 of the 10 replications differing; in SR-03A's one-hour runs under random demand a rise is not established (paired by seed over 200 runs of `benchmarks/plant_deadlock_survey.py --random 5160000:5160200` under each policy, the difference in mean lateness is +0.13 ± 0.61 s), while the B missions take about 6 s longer (+6.2 ± 0.7 s). In SR-04, whose allowance is two hours, with no margin about a quarter of the orders were staged after their appointment and none was late; with the reference set's margin, 8, 42 and 22 of 778, 815 and 763 on the three seeds of AC-54, as under `AssignAtRelease`. A larger `margin_factor`, or a `margin` in seconds, starts each retrieval earlier still, `controller(area_assignment=policy("area_assignment", "AssignAtRetrievalStart", margin=300))` with `policy` imported from `simulatte.intralogistics.plant`, at the cost of less time in the rack; `AssignAtRelease` is the other end.
- **Vehicles are points and passing is free.** The reference scenarios give every vehicle a `vehicle_length` of 0, and two vehicles pass on a two-lane backbone at no cost in room or time; a real vehicle has a body and passing costs it. The model has neither, so its runs do not show what passing costs ([issue #115](https://github.com/dmezzogori/simulatte/issues/115), and the guide's [two-lane backbones](../guides/plant.md#traffic-backbones-rows-and-aisles)).
- **A policy of your own meets the limits of the rules it does not keep.** The reference policies keep one active mission per staging row (for fleet C as for fleet B) and per rack aisle; a policy that queues several vehicles for one row or aisle can deadlock under `WaitOnly`, and two C vehicles deadlock at a dock with one staging area without the row rule.
- **A standstill is not a failure.** Read a replication with a stuck wait open at its end, or no mission concluded for a long time while work is pending, before averaging it (step 8).

The guide's [Known limits of traffic](../guides/plant.md#known-limits-of-traffic) and [Reference policies](../guides/plant.md#reference-policies) give the measurements behind each line, and the benchmarks `benchmarks/plant_policy_safety.py`, `plant_deadlock_survey.py` and `plant_load.py` rerun them.

## Next

- [The plant warehouse model](../guides/plant.md)
- [Experiments](../guides/experiments.md)
- [Plant examples](../examples/intralogistics.md#plant-reference)
