# Example: demand drawn from profiles

This script runs the small reference plant with orders drawn from SKU profiles, where the reference plant itself
has one fixed order. Read it when your study needs a demand with many SKUs, some ordered far more often than
others. Every slot has a named policy.

**File:** [`examples/plant_reference.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_reference.py)

## What it shows

- **A demand described by classes.** Twelve SKUs in three classes, A, B and C, with the share of each class in
  the SKUs and in the pallets, and the share of orders that hold one SKU alone.
- **`prepare_demand`.** It constructs the profiles from the classes once, saves them in the configuration and
  returns a report of what it did. A run uses the saved profiles.
- **The registry.** `REFERENCE_POLICIES` holds the named policies of every slot, and `plant_controller` builds
  a controller from names. A slot left empty is refused by `build_plant` before anything is built.
- **Expected against observed.** `report.versus(...)` sets the shares the profiles lead one to expect beside
  those of the orders drawn.

## Run it

```bash
python examples/plant_reference.py
```

```text
The small reference plant with the built-in demand generator
Registry: 18 policies in 9 slots
Profiles: 4 constructed in 1 attempt(s)
Calibration: simplified mode, target mono-SKU share 0.450, expected 0.450
Notices: 0; warnings: 0
Expected class shares: A 0.500, B 0.300, C 0.200
Sizer: the counts it computes equal the given ones: True
Without a rest policy: PreflightError, nothing was built
Horizon 3600 s; orders issued 5, completed 3
Demand, expected against observed over the 5 orders of the run:
  class A: share 0.500 against 0.800
  class B: share 0.300 against 0.033
  class C: share 0.200 against 0.167
  orders of one SKU: 0.450 against 0.800
Demand, expected against observed over 2000 orders drawn alone:
  SKU  1 (A): share 0.333 against 0.314, in 0.41 of the orders against 0.38
  SKU  2 (A): share 0.167 against 0.164, in 0.27 of the orders against 0.27
  SKU  3 (B): share 0.100 against 0.105, in 0.22 of the orders against 0.24
  SKU  4 (B): share 0.083 against 0.085, in 0.13 of the orders against 0.14
  SKU  5 (B): share 0.067 against 0.071, in 0.16 of the orders against 0.17
  SKU  6 (B): share 0.050 against 0.056, in 0.11 of the orders against 0.12
  SKU  7 (C): share 0.044 against 0.044, in 0.13 of the orders against 0.13
  SKU  8 (C): share 0.040 against 0.042, in 0.12 of the orders against 0.13
  SKU  9 (C): share 0.036 against 0.036, in 0.09 of the orders against 0.08
  SKU 10 (C): share 0.031 against 0.029, in 0.05 of the orders against 0.05
  SKU 11 (C): share 0.027 against 0.030, in 0.06 of the orders against 0.07
  SKU 12 (C): share 0.022 against 0.024, in 0.04 of the orders against 0.04
  class A: share 0.500 against 0.477
  class B: share 0.300 against 0.317
  class C: share 0.200 against 0.205
  orders of one SKU: 0.450 against 0.436
Order 1: loading end 2130.3 s, deadline 2478.0 s
Lateness of order 1: 0.0 s
A missions: 25 concluded, mean 27.1 s from confirmation
B missions: 24 concluded, mean 56.1 s from confirmation
C missions: 18 concluded, mean 41.8 s from confirmation
Demand trace: 5 orders, sha256:99395afec5c2f53c48c7f63e6e84db599c3d78c92a5fa680309a7d16404114ce
Failures: none
```

Two lines report the preparation:

- **`Calibration: simplified mode`.** In simplified mode you give the share of orders that hold one SKU, here
  0.450, and `prepare_demand` sets the concentration of every profile to reach it. The line gives the target and
  the share that the calibrated profiles are expected to give.
  [The share of one-SKU orders](../reference/profiles.md#the-share-of-one-sku-orders) describes both modes.
- **`Sizer: ...`.** The script takes the counts of lines, docks, rack modules and vehicles out of the
  configuration and has the [sizer](../reference/sizing.md) compute them from this demand. `True` says that the
  sizer returns the counts of the small reference plant.

The five orders of the run say little about the demand: class B has 0.300 of the expected pallets and 0.033 of
the observed ones. Over 2,000 orders drawn from the generator alone, each share is within a few hundredths of
the expected one.

The figures that depend on the orders can differ on another platform, where the maths library rounds
differently; the lines about the profiles, the calibration and the sizer do not.
[Profiles](../reference/profiles.md) describes profiles, their construction and the report.

## The script

```python { .run }
r"""The plant warehouse with its built-in demand generator and its named reference policies.

The plant is the small reference plant: one production line, a rack block of 24 slots, a dock with two
staging areas, one vehicle in each of the three fleets. Its orders here are drawn, not listed: twelve SKUs in three
classes, four profiles that are constructed from the shares of the classes, and orders of six pallets that arrive about
every 600 s. Nothing in the script is a policy of yours: every slot is filled by a registry name.

1. The configuration says what the demand is: the shares of the three classes, how many profiles there are and how many
   of them each SKU belongs to, and that 45 % of the orders are of one SKU alone (the mono-SKU share).
2. ``prepare_demand`` constructs the profiles, calibrates their concentrations to the mono-SKU share and reports what
   it did. A run uses the profiles it saved in the configuration and never builds them again; the sizer reads the
   pallet shares that ``demand_shares`` computes from them.
3. ``plant_controller`` fills every slot from ``REFERENCE_POLICIES``. A slot that is not named stays empty and
   ``build_plant`` refuses the controller before it builds anything: the plant has no default policy.
4. ``builtin_demand()`` is the demand of the run. The plant's KPIs are attached before it, and the run stops at 3600 s.
5. The orders that the run issued are summarised and printed beside what the profiles lead one to expect.

The orders are drawn with the methods of ``random.Random`` from streams of the run's seed. For one seed they are the
same on every supported interpreter on one platform, and they are not guaranteed to be the same on another platform,
where the maths library can differ in the last place of a logarithm: the numbers this script prints for the drawn
orders can differ between machines. To give two runs the same orders on any machine, record the demand trace of one
(``plant.demand_trace``) and replay it in the other (``examples/plant_user_policy.py``); the trace's hash is the
identity of a demand.
"""

from __future__ import annotations

from decimal import Decimal

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.plant import (
    REFERENCE_POLICIES,
    DemandConfig,
    DemandContext,
    DemandSummary,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    PlantController,
    PreflightError,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    observed_summary,
    plant_controller,
    plant_environment,
    prepare_demand,
    size,
)

# --- The configuration ----------------------------------------------------------------------------------------------


def vehicle(*, lifts: bool) -> VehicleConfig:
    """A vehicle of 1 m/s with the small reference plant's service times and body, 2 m long and 0.8 m wide with a gap
    of 0.5 m; fleets A and B lift at 0.5 m/s, C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=2,
        vehicle_width=0.8,
        min_gap=0.5,
        **(lift if lifts else {}),
    )


def reference_plant() -> PlantConfig:
    """The small reference plant (every count given by hand) with orders drawn from automatic profiles.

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
        production=ProductionConfig(pallet_production_time=5, N_lines=1, line_utilization=1, k=1200, safety_factor_k=1),
        docks=DockConfig(N_docks=1, staging_areas_by_dock=2, g_s=0.8, g_d=0.8, dock_utilization=1),
        warehouse=WarehouseConfig(
            warehouse_layout="longitudinal",
            rack_span_positions=3,
            n_levels=2,
            n_cross_aisles=0,
            N_x=2,
            N_y=1,
            aspect_ratio=0.5,
            target_occupancy=0.8,
            search_radius=0,
            aisle_clear_width=3,
        ),
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True, passing_speed=0.5),
        fleets=FleetsConfig(
            A=vehicle(lifts=True),
            B=vehicle(lifts=True),
            C=vehicle(lifts=False),
            N_A=1,
            N_B=1,
            N_C=1,
            fleet_utilization={"A": 1, "B": 1, "C": 1},
            fleet_availability={"A": 1, "B": 1, "C": 1},
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


# --- The policies: names from the registry -------------------------------------------------------------------------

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
"""The reference set: one registry name for each slot this plant needs; charging is left out because its battery is
inactive. ``AssignAtRetrievalStart`` gives an order its staging area when its retrieval must start, so that its pallets
wait in the rack until then. ``AssignAtRelease``, the other named policy of the slot, gives the area at the order's
release."""


def controller(**slots: object) -> PlantController:
    """The controller of the reference set; a slot given here replaces its name, by another name or an object."""
    return plant_controller(**(REFERENCE_SET | slots))


def show(rows: tuple[dict, ...], label: str, *, every_sku: bool = False) -> None:
    """Print the expected and the observed shares of a ``DemandReport.versus`` table."""
    print(f"Demand, expected against observed over {label}:")
    for row in rows:
        if row["kind"] == "class":
            print(f"  class {row['key']}: share {row['expected_share']:.3f} against {row['observed_share']:.3f}")
        elif row["kind"] == "mono":
            print(f"  orders of one SKU: {row['expected_share']:.3f} against {row['observed_share']:.3f}")
        elif every_sku:
            print(
                f"  SKU {row['key']:>2} ({row['class']}): share {row['expected_share']:.3f} against "
                f"{row['observed_share']:.3f}, in {row['expected_presence']:.2f} of the orders against "
                f"{row['observed_presence']:.2f}"
            )


# --- The run ---------------------------------------------------------------------------------------------------------


def main() -> None:
    config = reference_plant()
    print("The small reference plant with the built-in demand generator")
    named = sum(len(names) for names in REFERENCE_POLICIES.values())
    print(f"Registry: {named} policies in {len(REFERENCE_POLICIES)} slots")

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

    # The sizer reads the demand through the pallet shares of the saved profiles.
    shares = demand_shares(config)
    assert shares is not None
    counts = ("production.N_lines", "docks.N_docks", "warehouse.N_x", "warehouse.N_y", "fleets.N_A", "fleets.N_B")
    base = config.with_overrides(dict.fromkeys((*counts, "fleets.N_C"), None))
    sizing = size(DemandSummary.from_config(base, pallet_shares=shares), Targets.from_config(base), base)
    assert sizing.ok and sizing.config is not None
    same = all(sizing.config.get(path) == config.get(path) for path in (*counts, "fleets.N_C"))
    print(f"Sizer: the counts it computes equal the given ones: {same}")

    # No slot has a default: a controller that leaves one empty is refused before anything is built.
    try:
        build_plant(plant_environment(config), config, controller=controller(rest=None), demand=builtin_demand())
    except PreflightError:
        print("Without a rest policy: PreflightError, nothing was built")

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

    if orders and orders[0].loading_end is not None:
        first = orders[0]
        print(f"Order 1: loading end {first.loading_end:.1f} s, deadline {first.deadline:.1f} s")
        print(f"Lateness of order 1: {max(0.0, first.loading_end - first.deadline):.1f} s")
    else:
        print("Order 1: not complete")
    for kind in "abc":
        count = kpis.get(f"coordinator/{kind}_missions", 0.0)
        mean = kpis.get(f"coordinator/{kind}_mission_time_mean")  # absent when no mission concluded
        mean_text = "no mission concluded" if mean is None else f"mean {mean:.1f} s from confirmation"
        print(f"{kind.upper()} missions: {count:.0f} concluded, {mean_text}")
    print(f"Demand trace: {len(drawn)} orders, {plant.demand_trace.sha256}")
    print(f"Failures: {failure}")


if __name__ == "__main__":
    main()
```
