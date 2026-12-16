# Intralogistics examples

The examples of the intralogistics package are on pages of their own: [Simple](../intralogistics/examples/simple.md),
[Intermediate](../intralogistics/examples/intermediate.md), [Advanced](../intralogistics/examples/advanced.md),
[Traffic](../intralogistics/examples/traffic.md) and [Components](../intralogistics/examples/components.md), listed in
the [examples overview](../intralogistics/examples/index.md). This page holds the five examples of the plant warehouse.

See also: [Intralogistics API](../api/intralogistics.md)

| Example | Layout | AGVs | SKUs | Key features |
|---------|--------|------|------|--------------|
| [Plant mini](#plant-mini) | 124 nodes (generated) | 3 | 2 | `sr01_config()`, `FixedComposer`, `plant_controller` with registry names, `TraceRecorder`, `simulatte view` |
| [Plant warehouse](#plant-warehouse) | 124 nodes (generated) | 3 | 2 | `PlantConfig`, `size`, a policy for every plant slot, `DemandTrace`, `attach_kpis()`, `WaitOnly` |
| [Plant reference](#plant-reference) | 124 nodes (generated) | 3 | 12 | `prepare_demand`, `builtin_demand()`, `DemandReport`, `plant_controller` with registry names |
| [Plant user policy](#plant-user-policy) | 124 nodes (generated) | 3 | 12 | a retrieval policy of your own among named ones, a demand trace written and replayed |
| [Plant realistic](#plant-realistic) | 719 nodes (generated) | 22 | 40 | `Profiles.automatic()`, `size` from target utilisations with headroom, a rack of nine aisles, `k` above `k_reference`, an active battery with `EnergyAware`, `StandardTrafficPolicy` |

The commands under "Run it" on this page are written for a checkout of the repository, from its root: `examples/<name>.py` is a path in the checkout, and `uv run --extra plot` and `uv run --all-extras` select the checkout's own extras. With the package installed in your own project ([Installation](../introduction/installation.md)), download the script from `examples/` into the project and run `uv run python <name>.py`, after `uv add "simulatte[plot]"` for the scripts that plot; the viewer needs `uv add "simulatte[studio]"`, and then `uv run simulatte view <file>.simtrace` is the command (in a checkout, `uv sync --all-extras` installs the extras once, and the viewer also needs Studio's frontend built, as [Studio: development and verification](../development/studio.md#build-the-workspace) describes: without it, `simulatte view` stops with "Studio assets missing or stale").

---

## Plant mini

**File:** [`examples/plant_mini.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_mini.py)

A mini warehouse in one short script: SR-01 of the plant model (one production line, a rack block of 24 slots, a dock with two staging areas, one vehicle in each of the three fleets) with its own orders (4 pallets of S1 and 2 of S2) one every 900 s, every slot filled by a named reference policy, run for three simulated hours. It is also the [plant guide's](../guides/plant.md#a-first-plant) first plant.

**What it demonstrates:**

- **A public reference configuration** --- `sr01_config()` with two overrides (`with_overrides`: the interarrival time and the length of the run) and its orders from `builtin_demand(composer=FixedComposer())`
- **Policies by name** --- `plant_controller` with the reference set of the registry, the area assignment being `AssignAtRetrievalStart`
- **The plant's KPIs** --- `attach_kpis()` before the run, then the orders completed as `plant.orders()` lists them beside the KPIs `orders_due_completed` (of the orders whose deadline is in the window) and `orders_completed` (completed in it), which count other orders ([why](../guides/plant.md#a-first-plant)), the late share and the utilisation of each fleet
- **A recording for Studio** --- a `TraceRecorder` on the environment before `build_plant` and `env.close()` after the run write `plant_mini.simtrace` to the current directory; open it with `simulatte view plant_mini.simtrace` (the `studio` extra)

**Output:**

```
t = 10800 s; 11 orders issued, 10 completed
orders_due_completed 9 of 9 due in the window, orders_completed 10
late share 0.0, mean lateness 0.0 s
fleet A: utilisation 0.17
fleet B: utilisation 0.37
fleet C: utilisation 0.24
```

The script takes about a second. The orders of the next examples are drawn from profiles.

**Run it:**

```bash
uv run python examples/plant_mini.py
uv run simulatte view plant_mini.simtrace
```

The block below is the script as it stands. It has no Run button: the browser's Python cannot start the thread that writes the trace.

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

---

## Plant warehouse

**File:** [`examples/plant_warehouse.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_warehouse.py)

The plant model of `simulatte.intralogistics.plant`, in its first reference scenario (SR-01): one production line, a longitudinal rack block of 24 slots, a dock with two staging areas, one vehicle in each of the three fleets, and five orders of six pallets, one every 600 s, in a run of one hour. The library builds the network and fixes the physical rules; the script writes the policy of every slot that is left to the user. See the [plant guide](../guides/plant.md).

**What it demonstrates:**

- **The configuration as a file** --- `PlantConfig` written to a temporary JSON file and read back, as an experiment declares it
- **The sizer** --- `size` computes the counts that the configuration gives by hand from the demand, with exact arithmetic, and reports `k_reference` and the nominal utilisations
- **A policy of your own for every slot** --- area assignment, storage, retrieval and the missions of fleets A and B and of fleet C are written in the script; rest and charging are the fleet layer's stock slots, traffic is `WaitOnly` and routing `ShortestDistanceRouter`. The missions slots keep the two rules of the reference policies, at most one active mission per staging row (`view.held_rows`, for fleets B and C) and per rack aisle (`view.held_aisles`)
- **A demand trace** --- the five orders are a `DemandTrace`, so the run calls no generator and its orders are identified by a SHA-256 hash that the run writes back unchanged
- **The plant's KPIs** --- `attach_kpis()` before the run, then the window means of the missions by type, read from `coordinator/<name>`

**Output:**

```
SR-01 plant warehouse
Sizer: the counts it computes equal the given ones: True; k_reference 484 s
Nominal utilisation: lines 0.19, A 0.31, B 0.45, C 0.51, docks 0.49, staging 1.25, staging_from_retrieval 0.47, aisles 0.55
Horizon 3600 s; orders issued 5, completed 3
Order 1: loading end 2052.3 s, deadline 2400.0 s
Lateness of order 1: 0.0 s
A missions: 30 concluded, mean 27.7 s from confirmation
B missions: 30 concluded, mean 61.5 s from confirmation
C missions: 18 concluded, mean 42.1 s from confirmation
Demand trace: 5 orders, sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c
Failures: none
```

Three of the five orders are complete at 3600 s. The nominal staging utilisation of 1.25 is SR-01's design, counted with each area held from the release, and the scenario is accepted on its first order. Order 1 leaves at 2052.3 s, 347.7 s before its deadline. The 30 A and 30 B missions are the 30 pallets of the five orders, all of them produced and stored by the end; the 18 C missions are the pallets of the three trucks that were loaded.

**Run it:**

```bash
uv run python examples/plant_warehouse.py
```

### Run it in the browser

```python { .run }
r"""The plant warehouse model: a configuration, the sizer, a policy of your own for every slot, a demand trace.

The plant is the finished-goods warehouse of a production plant: production lines, a block of multi-level racks,
staging areas of three rows, docks with trucks and three fleets of vehicles (A from the lines into the racks, B from the
racks into the staging areas, C from the staging areas into the trucks). The library fixes the physical rules and the
network; every decision they leave open belongs to a slot that you fill. This script is the first reference scenario,
SR-01: one line, one dock with two staging areas, one vehicle in each fleet and five orders of six pallets.

1. The configuration is written to a JSON file and read back, as an experiment declares it as an input file.
2. The sizer computes the counts that the configuration gives by hand, from the demand, as a check on SR-01's.
3. The controller fills every slot: area assignment, storage, retrieval and the missions of fleets A and B and of fleet
   C are written here; rest and charging are the stock slots of the fleet layer; traffic is ``WaitOnly`` and routing
   ``ShortestDistanceRouter``. Charging is asked for only when the configuration has an active battery.
4. The five orders are a ``DemandTrace``, so the run calls no generator and its orders are identified by a hash.
5. The plant's KPIs are attached before the run, which stops at 3600 s.

The policies are written for this scenario, not reference policies. They keep the two rules of the reference policies
that a plant under ``WaitOnly`` needs: at most one active mission in a staging row, for fleet B and fleet C alike, and
at most one in a rack aisle. Each fleet has one vehicle here, but the rules are what keeps the policies sound when you
add vehicles: without the row rule two C vehicles can deadlock at a dock with one staging area (see the guide's known
limits).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import Assign, NearestParking, ShortestDistanceRouter, ThresholdThenFull, Wait, WaitOnly
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    AssignArea,
    CustomComposer,
    DemandConfig,
    DemandSummary,
    DemandTrace,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    Order,
    PlantConfig,
    PlantController,
    ProductionConfig,
    RunConfig,
    SkuRecord,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    size,
)

if TYPE_CHECKING:
    from enum import StrEnum

    from simulatte.intralogistics import AGV, Pallet, Position
    from simulatte.intralogistics.plant import PlantView, ShippingOrder
    from simulatte.intralogistics.sku import SKU

# --- The configuration ----------------------------------------------------------------------------------------------


def vehicle(*, lifts: bool) -> VehicleConfig:
    """A vehicle of 1 m/s with the service times of SR-01; fleets A and B lift at 0.5 m/s, fleet C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **(lift if lifts else {}),
    )


def sr01() -> PlantConfig:
    """SR-01 (companion section 16.1): a longitudinal warehouse of 2 x 1 modules, every count given by hand."""
    return PlantConfig(
        demand=DemandConfig(
            skus=(SkuRecord("S1"), SkuRecord("S2")),
            sku_count=2,
            Q=6,
            composition=CustomComposer(
                identity="fixed", version="1", parameters={"composition": [["S1", 4], ["S2", 2]]}
            ),
            order_interarrival_time=Dist.constant(600),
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
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True),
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
        # The plant uses the environment's seed, never run.seed (a replication's seed is the environment's).
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


def five_orders() -> DemandTrace:
    """SR-01's orders: one every 600 s from 600 s, each of 4 pallets of S1 and 2 of S2, the truck due 1200 s after the
    issue and the loading deadline 600 s after that."""
    return DemandTrace(
        ("S1", "S2"),
        tuple(
            Order(
                sequence=n,
                issue=600.0 * n,
                composition=(("S1", 4), ("S2", 2)),
                appointment=600.0 * n + 1200.0,
                deviation=0.0,
                deadline=600.0 * n + 1800.0,
            )
            for n in range(1, 6)
        ),
    )


# --- The slots -------------------------------------------------------------------------------------------------------


class AssignWhenReleasable:
    """Area assignment: orders by appointment; the first that is releasable (appointment less ``k``) gets the first
    free area. With no free area it answers None and is asked again when an area is freed; with none releasable it asks
    again at the next release."""

    listens: frozenset[StrEnum] = AREA_ASSIGNMENT_TRIGGERS

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        free = view.free_areas()
        if not free:
            return None
        later = []
        for order in sorted(view.eligible(), key=lambda order: (order.appointment, order.sequence)):
            if order.release <= view.now:
                return AssignArea(order, free[0])
            later.append(order.release)
        return Wait(until=min(later)) if later else None


class NearestSlots:
    """Storage: the free rack slots by route distance from the pallet's line, nearest first. A helper slot proposes and
    reserves nothing: the missions slot chooses among its answers."""

    def choose(self, view: PlantView, pallet: Pallet) -> list[Position]:
        origin = pallet.holder
        assert origin is not None
        ranked = [(view.distance(origin, slot, loaded=True), n, slot) for n, slot in enumerate(view.free_slots())]
        return [slot for distance, _, slot in sorted(ranked, key=lambda entry: entry[:2]) if distance < float("inf")]


class OldestPallets:
    """Retrieval: the available pallets of a SKU, the one that entered the warehouse first first."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> list[Pallet]:
        return sorted(view.stock(sku), key=lambda pallet: (view.entered_at(pallet) or 0.0, view.ordinal(pallet)))


def nearest(view: PlantView, vehicles: tuple[AGV, ...], pallet: Pallet) -> AGV | None:
    """The vehicle with the cheapest route to the pallet from where its next travel would start, or None."""
    origin = pallet.holder
    assert origin is not None
    costs = [
        (view.route_cost(agv, view.start_node(agv, pick_up=origin), origin), n, agv) for n, agv in enumerate(vehicles)
    ]
    costs = [entry for entry in costs if entry[0] < float("inf")]
    return min(costs, key=lambda entry: entry[:2])[2] if costs else None


class StoreThenRetrieve:
    """Missions of fleets A and B, one mission per answer and none queued. A pallet ready on a line goes, with the
    nearest free A vehicle, to the first slot the storage slot proposes; else, for the assigned orders by appointment,
    the first pallet the retrieval slot proposes for a SKU with a positive residual goes to the order's next drop-off
    position with the nearest free B vehicle. A request whose rack slot lies in an aisle held for the vehicle, or whose
    drop-off position lies in a row held for it, is passed over: the reference policies keep one active mission per
    rack aisle and per staging row (rules of the policies, not of the plant)."""

    listens: frozenset[StrEnum] = MISSIONS_AB_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        for pallet in view.ready_pallets():
            agv = nearest(view, view.free_vehicles(view.fleet_of("A")), pallet)
            if agv is None:
                continue
            held = view.held_aisles(agv)
            slot = next((slot for slot in view.storage(pallet) if view.aisle_of(slot) not in held), None)
            if slot is not None:
                return Assign(pallet, slot, agv)
        vehicles = view.free_vehicles(view.fleet_of("B"))
        if not vehicles:
            return None
        for order in sorted((order for order in view.orders() if order.area is not None), key=lambda o: o.appointment):
            destination = view.drop_position(order)
            if destination is None:
                continue
            for sku, _ in order.composition:
                if order.residual(sku) <= 0:
                    continue
                for pallet in view.retrieval(order, sku):
                    agv = nearest(view, vehicles, pallet)
                    if agv is None or view.row_of(destination) in view.held_rows(agv):
                        continue
                    if view.aisle_of(pallet.holder) not in view.held_aisles(agv):
                        return Assign(pallet, destination, agv)
        return None


class LoadNextPallet:
    """Missions of fleet C: for the orders whose truck is at its dock, the pallets of the current column by decreasing
    row go to the truck's first free position with the nearest free C vehicle that the dedication allows; a pallet in a
    row held for that vehicle is passed over (one active mission per staging row, as for fleet B)."""

    listens: frozenset[StrEnum] = MISSIONS_C_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        vehicles = view.free_vehicles(view.fleet_of("C"))
        for order in sorted((order for order in view.orders() if order.truck is not None), key=lambda o: o.assignment):
            destination, truck = view.truck_position(order), order.truck
            if destination is None or truck is None:
                continue
            dedicated = view.dedicated_to(truck)
            allowed = tuple(
                agv for agv in vehicles if dedicated in (None, agv) and view.dedication(agv) in (None, truck)
            )
            for pallet in view.pick_pallets(order):
                agv = nearest(view, allowed, pallet)
                if agv is not None and view.row_of(pallet.holder) not in view.held_rows(agv):
                    return Assign(pallet, destination, agv)
        return None


def controller(config: PlantConfig) -> PlantController:
    """Every slot filled: the five above, the stock rest slot and, with an active battery, the stock charging slot,
    ``WaitOnly`` for traffic and the shortest route."""
    battery = config.with_defaults().energy.battery == "active"
    return PlantController(
        area_assignment=AssignWhenReleasable(),
        storage=NearestSlots(),
        retrieval=OldestPallets(),
        missions_ab=StoreThenRetrieve(),
        missions_c=LoadNextPallet(),
        rest=NearestParking(),
        charging=ThresholdThenFull(threshold=0.2) if battery else None,
        traffic=WaitOnly(),
        routing=ShortestDistanceRouter(),
    )


# --- The run ---------------------------------------------------------------------------------------------------------


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "plant.json"
        sr01().write(path)
        config = PlantConfig.read(path)  # an experiment declares this file as an input

        # The sizer computes, from the demand, the counts that SR-01 gives by hand (here the same ones).
        counts = ("production.N_lines", "docks.N_docks", "warehouse.N_x", "warehouse.N_y", "fleets.N_A", "fleets.N_B")
        base = config.with_overrides(dict.fromkeys((*counts, "fleets.N_C"), None))
        report = size(DemandSummary.from_config(base), Targets.from_config(base), base)
        assert report.ok and report.config is not None
        same = all(report.config.get(path) == config.get(path) for path in (*counts, "fleets.N_C"))
        utilization = ", ".join(f"{key} {float(value):.2f}" for key, value in report.utilizations.items())
        print("SR-01 plant warehouse")
        print(
            f"Sizer: the counts it computes equal the given ones: {same}; k_reference {report.values['k_reference']} s"
        )
        print(f"Nominal utilisation: {utilization}")

        # plant_environment(config) is the usual constructor (the environment's seed is run.seed, its warm-up
        # run.warm_up); the plain Environment() here has the same warm-up, 0, and lets the fixture generator record it.
        with Environment() as env:
            plant = build_plant(env, config, controller=controller(config), demand=five_orders())
            collectors = plant.attach_kpis()
            try:
                plant.run()
                failure = "none"
            except RunFailure as error:
                failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s"
            kpis = collectors.plant.scalars()

            orders = plant.orders()
            done = [order for order in orders if order.completed]
            stopped = "Horizon" if env.failure is None else "Stopped"
            print(f"{stopped} {env.now:.0f} s; orders issued {len(orders)}, completed {len(done)}")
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
            written = Path(directory) / "demand-trace.jsonl"
            plant.demand_trace.write(written)
            print(f"Demand trace: {len(plant.demand_trace.orders)} orders, {DemandTrace.read(written).sha256}")
            print(f"Failures: {failure}")


if __name__ == "__main__":
    main()
```

---

## Plant reference

**File:** [`examples/plant_reference.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_reference.py)

The plant of the previous example with its orders drawn by the plant's **built-in demand generator** and every slot filled by a **named reference policy**: twelve SKUs in three classes, four profiles constructed from the shares of the classes, `Q` of 6 and orders about every 600 s, run for an hour. Nothing in the script is a policy of yours. The [plant tutorial](../tutorials/plant-warehouse.md) reads it piece by piece, and the guide's sections on [the demand generator](../guides/plant.md#the-built-in-demand-generator) and [the reference policies](../guides/plant.md#reference-policies) give the rules.

**What it demonstrates:**

- **Automatic profiles and their report** --- `prepare_demand` constructs the profiles from the shares of the three classes, calibrates their concentrations so that 45 % of the orders hold one SKU, saves both in the configuration and reports what it did (`DemandReport`); `demand_shares` gives the sizer the pallet shares of the saved profiles
- **Policies by name** --- `plant_controller` fills every slot from the registry (`REFERENCE_POLICIES`); a slot left out is refused by `build_plant` before anything is built, which the script shows
- **The built-in demand** --- `builtin_demand()` draws the orders of the run, and `report.versus(...)` sets the shares that the profiles lead one to expect beside those of the orders: the five orders of the hour, then 2000 orders drawn from the generator alone
- **The plant's KPIs and a demand trace** --- order 1's lateness, the mean mission time by type, the trace hash and what ended the run

**Output:**

```
SR-01 with the built-in demand generator
Registry: 18 policies in 9 slots
Profiles: 4 constructed in 1 attempt(s)
Calibration: simplified mode, target mono-SKU share 0.450, expected 0.450
Notices: 0; warnings: 0
Expected class shares: A 0.500, B 0.300, C 0.200
Sizer: the counts it computes equal SR-01's: True
Without a rest policy: build_plant: the controller leaves the required slots empty: rest (F-20); nothing was built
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

The orders are drawn with the methods of `random.Random`: for a seed they were the same on every CPython from 3.12 to 3.15 and on PyPy 3.12 on one platform and are not guaranteed to be the same on another platform (the maths library can differ in the last place of a `log`), so the numbers computed from them (the observed shares, the missions, the trace hash) can differ on your machine. The expected class shares, the calibration's target, the result of the sizer, the refusal of a controller without a rest policy and `Failures: none` do not depend on the draws; the number of attempts of the construction is a draw too.

**Run it:**

```bash
uv run python examples/plant_reference.py
```

### Run it in the browser

```python { .run }
r"""The plant warehouse with its built-in demand generator and its named reference policies.

SR-01 is the first reference scenario of the plant model: one production line, a rack block of 24 slots, a dock with two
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

The orders are drawn with the methods of ``random.Random`` from streams of the run's seed. For one seed they were the
same on every CPython from 3.12 to 3.15 and on PyPy 3.12 on one platform, and they are not guaranteed to be the same on
another platform (the maths library can differ in the last place of a ``log``): the numbers this script prints for the
drawn orders can differ between machines. To give two runs the same orders on any machine, record the demand trace of
one (``plant.demand_trace``) and replay it in the other (``examples/plant_user_policy.py``); the trace's hash is the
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
    """A vehicle of 1 m/s with the service times of SR-01; fleets A and B lift at 0.5 m/s, fleet C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **(lift if lifts else {}),
    )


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
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True),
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
"""The reference set: one registry name for each slot SR-01 needs; charging is left out because its battery is
inactive. ``AssignAtRetrievalStart`` gives an order its staging area when its retrieval must start, so that its pallets
wait in the rack until then; SR-01 as the companion lists it names ``AssignAtRelease``, which gives the area at the
order's release."""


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
    print("SR-01 with the built-in demand generator")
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
    print(f"Sizer: the counts it computes equal SR-01's: {same}")

    # No slot has a default: a controller that leaves one empty is refused before anything is built.
    try:
        build_plant(plant_environment(config), config, controller=controller(rest=None), demand=builtin_demand())
    except PreflightError as error:
        print(f"Without a rest policy: {error}")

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

---

## Plant user policy

**File:** [`examples/plant_user_policy.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_user_policy.py)

The same plant and demand with **one slot of your own**. `LowestLevelPallet`, a retrieval policy written in the script (the available pallet on the lowest level, ties by the time it entered the warehouse; it reads only the view's queries), replaces `FifoPallet` in `plant_controller`. The first run uses `FifoPallet` and the built-in demand and writes its demand trace; the second uses `LowestLevelPallet` and replays that trace, so that it calls no generator and its orders are the first run's.

**What it demonstrates:**

- **A policy of your own beside named ones** --- a `choose(view, order, sku)` method that answers the pallets best first, and `controller(retrieval=LowestLevelPallet())` in place of the name
- **A demand trace** --- `plant.demand_trace` written by the first run and read back as the `demand` of the second (D-71); both runs have the same trace hash, on every machine, and a difference between their KPIs is the effect of the policy
- **Side by side KPIs** --- the orders and the missions of the two runs, over three hours (in the first hour of SR-01 a retrieval policy has little to choose from)

**Output:**

```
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

The counts and the means come from the drawn orders and differ on another machine; the two hashes are equal everywhere.

**Run it:**

```bash
uv run python examples/plant_user_policy.py
```

### Run it in the browser

```python { .run }
r"""A reference plant with one slot of your own, and a demand trace that makes the comparison fair.

The plant and its demand are those of ``examples/plant_reference.py``: SR-01 with orders drawn from four automatic
profiles over twelve SKUs, and the reference set of named policies in every slot. Here one slot, retrieval, is replaced
by a policy written in this script, ``LowestLevelPallet``: of the pallets that a SKU has in the racks, the one on the
lowest level, ties by the time it entered the warehouse. It reads the plant only through the view's queries.

1. The first run uses the registry's retrieval policy, ``FifoPallet``, and the built-in demand. The orders it issues are
   written to a demand trace.
2. The second run uses ``LowestLevelPallet`` and replays that trace. It calls no generator, so its orders are the first
   run's orders, whatever the interpreter or the machine, and the two traces have the same hash. A difference between
   the two runs is the effect of the policy and of nothing in the demand.
3. The KPIs of the two runs are printed side by side. The runs last three hours: in the first hour of SR-01 the racks
   hold a pallet or two of each SKU and a retrieval policy has little to choose from.

A policy that draws takes the stream that ``attach(rng)`` gives it. This one draws nothing. Both runs have the same
seed, so the streams of the plant and of the other policies are the same too.
"""

from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from simulatte.failures import RunFailure
from simulatte.intralogistics.plant import (
    DemandConfig,
    DemandTrace,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    PlantController,
    ProductionConfig,
    Profiles,
    RunConfig,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    prepare_demand,
)

if TYPE_CHECKING:
    from simulatte.intralogistics import Pallet
    from simulatte.intralogistics.plant import DemandFactory, PlantView, ShippingOrder
    from simulatte.intralogistics.sku import SKU

# --- The configuration ----------------------------------------------------------------------------------------------


def vehicle(*, lifts: bool) -> VehicleConfig:
    """A vehicle of 1 m/s with the service times of SR-01; fleets A and B lift at 0.5 m/s, fleet C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **(lift if lifts else {}),
    )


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
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True),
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
"""The reference set: one registry name for each slot SR-01 needs; charging is left out because its battery is
inactive. ``AssignAtRetrievalStart`` gives an order its staging area when its retrieval must start, so that its pallets
wait in the rack until then; SR-01 as the companion lists it names ``AssignAtRelease``, which gives the area at the
order's release."""


def controller(**slots: object) -> PlantController:
    """The controller of the reference set; a slot given here replaces its name, by another name or an object."""
    return plant_controller(**(REFERENCE_SET | slots))


# --- The policy of your own -----------------------------------------------------------------------------------------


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


# --- The runs ---------------------------------------------------------------------------------------------------------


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


def main() -> None:
    # The profiles are constructed and saved once. Three hours, not one: with five orders the stock of a SKU is a pallet
    # or two and no retrieval policy has a choice to make.
    config = prepare_demand(reference_plant()).config.replace("run.observation_duration", 10800)
    print("SR-01, retrieval by FifoPallet and by LowestLevelPallet, one demand")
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

    print(f"{'KPI over the window':<34}{'FifoPallet':>14}{'LowestLevel':>14}")
    for name, label in (
        ("orders_due", "orders due"),
        ("orders_due_completed", "due orders completed"),
        ("lateness_mean", "mean lateness (s)"),
        ("a_missions", "A missions"),
        ("b_missions", "B missions"),
        ("c_missions", "C missions"),
        ("a_mission_time_mean", "A mission time, mean (s)"),
        ("b_mission_time_mean", "B mission time, mean (s)"),
        ("c_mission_time_mean", "C mission time, mean (s)"),
        ("b_loaded_distance_mean", "B loaded distance, mean (m)"),
        ("rack_occupancy_mean", "rack occupancy, mean (pallets)"),
    ):
        cells = [kpis.get(f"coordinator/{name}"), other.get(f"coordinator/{name}")]
        print(f"{label:<34}" + "".join(f"{'absent' if cell is None else format(cell, '.1f'):>14}" for cell in cells))


if __name__ == "__main__":
    main()
```

---

## Plant realistic

**File:** [`examples/plant_realistic.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_realistic.py)

A plant of a realistic size with drawn orders, whose docks and vehicles the sizer counts from target utilisations. Four production lines make pallets for 40 SKUs; fleet A (6 vehicles) stores them in a longitudinal rack block of 1,080 slots (4 x 9 modules of 3 places, two sides and 5 levels, so nine aisles); fleet B (8 vehicles) takes them into the 12 staging areas of 6 docks; fleet C (8 vehicles) loads them into the trucks. A truck of 33 pallets is ordered about every 12 minutes (exponential interarrival with a mean of 720 s), its appointment is 5 to 6 hours after the order and it has an hour to load (`loading_time_allowance`); every truck arrives exactly at its appointment (`arrival_deviation` is 0). The battery is active, 1 kWh at 0.0001 kWh per metre (10 km of travel) charged at 0.001 kWh/s, and the vehicles charge under `EnergyAware` by its registry name. Traffic is `StandardTrafficPolicy`, the policy the [plant guide](../guides/plant.md#traffic-policies-under-the-reference-policies) names for larger fleets and for fleets that charge. The network has 719 nodes. The other slots name the reference set's policies, with `AssignAtRetrievalStart` for area assignment (below); the reference set itself names `WaitOnly` and no charging policy, which this plant replaces by the two above.

**What it demonstrates:**

- **Drawn demand in its short form** --- `Profiles.automatic()` over 40 SKUs, `prepare_demand`, `builtin_demand()`
- **The sizer from target utilisations** --- the script gives the demand, the targets, `k` and the rack's shape; `size` counts the lines, the docks and the vehicles and sizes the rack, as described below
- **A rack that holds stock** --- `k` of 5 hours, far above the sizer's estimate, with `AssignAtRetrievalStart`
- **An active battery with a named charging policy** --- `EnergyAware` by its name, and the charges of each fleet
- **The KPIs of punctuality** --- orders due and completed, the late share, the mean lateness, the trucks' wait in the yard and the rack's occupancy
- **The sizer's warnings in full** --- the script prints the text of each warning, or that there is none

**Output:**

```
sizer: no warning
1080 rack slots, 4 lines, 6 docks, vehicles {'A': 6, 'B': 8, 'C': 8}
t = 39600 s; 18 orders due, 18 completed
late share 0.000, mean lateness 0 s
yard wait 56 s on average over 19 trucks
rack occupancy 566 pallets on average, 671 at most
fleet A: utilisation 0.57, 3 charges
fleet B: utilisation 0.54, 3 charges
fleet C: utilisation 0.45, 0 charges
```

The script observes 4 hours after a warm-up of 7 hours and takes about 27 s on an Apple M4 Pro (CPython 3.14.3 on macOS, arm64; load averages 1.82 at its start and 2.37 at its end, from other work). An order's appointment is 5 to 6 hours after it and its truck then has an hour to load, so an order issued at the start is due 6 to 7 hours later; a truck leaves once it is loaded (with `SEED = 1`, the first at 6.8 hours), and the window opens at 7 hours, once every deadline of the orders issued at the start has passed, rather than at 6 hours, among them. A KPI of a window in which no order due was completed, or no truck left the yard, is absent, and the script says so instead of printing a number. `HOURS = 24` observes a full day. The orders are drawn with the methods of `random.Random`, which are not guaranteed to give the same draws on another platform ([W91](../guides/plant.md#the-built-in-demand-generator)), so the counts and means it prints can differ on another machine; the sizer's line and the line of counts do not depend on the draws.

**How it is sized.** The script gives the demand, `k`, the target utilisations and the shape of the rack, and the sizer computes every count that the script does not give (`size`, S-01 to S-42; the plant guide's [sizing](../guides/plant.md#sizing)). The counts the script prints are the sizer's, so the method can be redone with another demand or other targets by changing the lines that hold them.

- *The targets.* This plant was first written with an order every 600 s, `k` of 4 hours and counts chosen by hand, 6, 8 and 8 vehicles and 6 docks. Their nominal utilisations there are 0.663, 0.591, 0.428 and 0.451; rounded up to the next multiple of 0.05 they are the targets 0.7, 0.6 and 0.45 for fleets A, B and C and 0.5 for the docks, for which the sizer gives those counts (other targets give them too: the step is taken from these). The script sets each of these targets one step of 0.05 lower, to 0.65, 0.55, 0.40 and 0.45, so that the plant has room above its demand, and gives an order every 720 s, so that the plant keeps about 20 vehicles: the sizer counts 6, 8 and 8 vehicles and 6 docks, at nominal utilisations of 0.59, 0.52, 0.38 and 0.38. A nominal utilisation grows in proportion to the orders, so fleet B, the first to reach its earlier target, reaches it with 16 % more orders (0.6 / 0.5185 = 1.16), fleets A and C with 19 % and the docks with 33 %. The lines' target is 0.85, the threshold of the sizer's warning: with the default of 1 the sizer counts 3 lines at a nominal 0.94 and warns (S-42); with 0.85 it counts 4, at 0.71, a value that counts the time a finished pallet waits for an A vehicle.
- *A rack of nine aisles.* `aspect_ratio=4` and `search_radius=0` make the sizer choose 4 x 9 modules (1,080 slots) instead of the 5 x 7 (1,050) that it chooses with its defaults and a radius of 1; the other counts are the same with either. The named missions policies keep one active mission per rack aisle, and the nominal utilisation of the aisles (S-41's `aisles`) is 0.66 with nine against 0.80 with seven. The choice comes from a measurement on an intermediate configuration of this example (an order every 600 s, `k` of 4 hours, the targets above, 7, 9 and 9 vehicles, 7 docks and the sizer's 5 x 7 rack, `aisles` 0.97) under `AssignAtRelease` with 10 % more orders (`benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRelease --interarrival 540`, a day each on seeds 2001 to 2004): 79 of the 646 orders completed of the 658 due were late and 12 were not completed, while the lines waited for a pick-up 0.54 to 0.64 of the day and fleets A, B and C were busy 0.50 to 0.53, 0.64 to 0.70 and 0.54 to 0.59; with nine aisles, and 7, 10 and 10 vehicles, none was late. That is consistent with the aisles limiting the pick-ups, not a proof of it, since the vehicles changed too. At this demand, on seeds 2001 to 2005 under `AssignAtRelease`, no order was late with either rack, at the demand given or with 10 % more orders (624 and 689 orders due), and the lines waited for a pick-up 0.26 to 0.49 of the day with nine aisles against 0.33 to 0.62 with seven.
- *`k` of 5 hours.* The sizer's estimate of `k`, `k_reference`, is 1,957.6 s for this plant (the production of an order and its retrieval by fleet B, at nominal times); with a `k` near it the rack would hold little, since production would start barely in time for the retrieval. A larger `k` starts production earlier, so the pallets wait in the rack until the order's retrieval starts (W96). `k` must not exceed the least lead time (S-33, `L_min >= k`), so the lead time is 5 to 6 hours. The sizer sizes the rack for the stock that `k` implies: 33 / 720 = 0.0458 pallets/s x 18,000 s = 825 pallets, 1,032 slots at the target occupancy of 0.8, and 1,080 by the modules of 30 slots. With `k` left to the sizer, it iterates `k` to 1,663 s and sizes a rack of 2 x 2 modules, 120 slots: two aisles then carry every storage and retrieval, at a nominal 2.06, and the sizer warns of them.
- *No warning.* The script prints each of the sizer's warnings in full (its path, value, text and rule), or `sizer: no warning`; for this plant there is none: its largest nominal utilisations are the lines' 0.71 and the aisles' 0.66. The staging utilisation from the release (`staging`, 2.27 here) counts each area as held from the order's release, `k` before the appointment, and is not warned. Counted from the retrieval start (`staging_from_retrieval`) it is 0.30, a lower bound: it counts an area from the sizer's nominal `T_B`, 995.5 s, before the appointment, while `AssignAtRetrievalStart` gives an order its area 3,841.2 s before it (below), so the areas are held longer than that value says.
- *The reference set's area assignment.* The script names `AssignAtRetrievalStart` by its registry name, as the reference set does. It gives an order a staging area when the order's retrieval must start, two estimates of fleet B's work for that order before its appointment, `2 x T_B(q)` (`margin_factor` 1, W103), where `T_B(q)` assumes fleet B working for that order alone (1,920.6 s for an order of 33 pallets here, so 3,841.2 s); among the free areas it takes one of the dock with the least committed work (W111). `AssignAtRelease` gives the area at the release, `k` before the appointment, and takes the first free area. The factor and the dock rule were chosen on SR-04 (its warm-up and seven days a run) and on this plant (a day a run), each on seeds 5101 to 5110, and confirmed on seeds 5211 to 5220: on this plant, against `AssignAtRelease` on the same seeds, the mean yard wait differed by -12.9 s [-32.9, 7.1] and -32.5 s [-43.9, -21.1] (95 % intervals of the paired difference), and no order of the 1,241 and 1,195 due was late under either. Those seeds are not among the seeds measured below.

**Measured over ten seeds.** Seeds 3001 to 3010 (`SEED`), each observing a full day (`HOURS = 24`) after the warm-up of 7 hours, on the platform above, four runs at a time. None of them was used to size or tune the plant: its counts were tuned on seeds 2001 to 2005, and the area assignment's factor on the seeds above. The script as it stands ran on each seed, its area assignment the reference set's with the script's traffic and charging policies, and so did the same script with `AssignAtRelease` in the area assignment slot and the other slots unchanged, so each seed gives a pair. The difference is the script's figure minus `AssignAtRelease`'s, as a mean over the ten seeds with its 95 % t interval (`simulatte.statistics.paired`). In a checkout, [`benchmarks/plant_realistic_seeds.py`](https://github.com/dmezzogori/simulatte/blob/main/benchmarks/plant_realistic_seeds.py) runs the script itself on these seeds by default and writes a record a run with `--json`, and [`benchmarks/plant_realistic_compare.py`](https://github.com/dmezzogori/simulatte/blob/main/benchmarks/plant_realistic_compare.py) prints the table below from the two files:

```bash
uv run --all-extras python benchmarks/plant_realistic_seeds.py --json script.jsonl
uv run --all-extras python benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRelease --json release.jsonl
uv run --all-extras python benchmarks/plant_realistic_compare.py release.jsonl script.jsonl \
  --labels '`AssignAtRelease`' "Reference set's area assignment (the script)"
```

A run of a day took 109 to 150 s there, and ten runs 6 minutes. The window is a day, so the charges are a day's.

| KPI | Reference set's area assignment (the script) | `AssignAtRelease` | Difference [95 % interval] |
|---|---|---|---|
| Orders due, completed | 1,169, 1,169 (109 to 129 due on a seed) | 1,169, 1,169 (109 to 129 due on a seed) | 0 (the same on every seed, no interval) |
| Late orders (difference: of the late share) | 0 on every seed | 0 on every seed | 0.0000 (the same on every seed, no interval) |
| Yard wait, mean | 41 s over 1,156 trucks; 1 to 74 s on a seed | 65 s over 1,160 trucks; 41 to 87 s on a seed | -23.7 s [-44.5, -3.0] |
| Yard wait, largest | 1,481 s; 100 to 1,481 s on a seed | 1,341 s; 629 to 1,341 s on a seed | -113 s [-394, 168] |
| Rack stock, mean (pallets) | 601; 554 to 661 on a seed | 421; 356 to 509 on a seed | +179 [170, 189] |
| Rack stock, largest (pallets) | 912; 763 to 912 on a seed | 852; 637 to 852 on a seed | +119 [93, 145] |
| Charges in the window, fleets A, B, C | 20.0, 29.4, 15.8 (19 to 22, 27 to 34, 13 to 17) | 18.0, 31.4, 16.4 (16 to 21, 28 to 34, 14 to 17) | +2.0 [1.0, 3.0], -2.0 [-3.1, -0.9], -0.6 [-1.1, -0.1] |
| Line idle (share of the window), lines L1, L2, L3, L4 | 0.34, 0.32, 0.31, 0.33 (0.23 to 0.43 on a line and seed) | 0.36, 0.35, 0.34, 0.36 (0.26 to 0.43 on a line and seed) | -0.018 [-0.034, -0.002], -0.029 [-0.045, -0.013], -0.031 [-0.063, 0.002], -0.030 [-0.053, -0.007] |
| Line's wait for a pick-up (share of the window), lines L1, L2, L3, L4 | 0.31, 0.34, 0.37, 0.37 (0.27 to 0.41 on a line and seed) | 0.28, 0.32, 0.34, 0.34 (0.26 to 0.40 on a line and seed) | +0.025 [0.010, 0.040], +0.025 [0.015, 0.035], +0.029 [0.006, 0.052], +0.033 [0.015, 0.052] |
| Utilisation, fleets A, B, C (least to largest of a seed) | 0.49 to 0.61, 0.50 to 0.62, 0.42 to 0.49 | 0.44 to 0.56, 0.52 to 0.60, 0.42 to 0.50 |  |

No run failed, and no order was late on any seed under either policy, so the late share is 0 in both columns. Every truck arrives exactly at its appointment (`arrival_deviation` is 0), so its wait in the yard is a wait from its appointment for its dock; under the script it was 41 s on average and reached 1,481 s on one seed. The script kept 179 more pallets in the rack on average than `AssignAtRelease` [170, 189], 601 pallets or 56 % of the 1,080 slots, which is the purpose of its area assignment: an order gets its area, and its pallets leave the rack, only when its retrieval must start; and its trucks waited 23.7 s less in the yard on average [-44.5, -3.0]. Its lines waited a little longer for a pick-up, 0.025 to 0.033 of the day more on each line, and were idle a little less (L3's interval reaches 0). By Little's law a pallet stays in the rack about 3.7 hours on average (601 pallets at the realised rate of 1,169 x 33 pallets in ten days, 0.0446 pallets/s). A line is idle while it is `free` (neither producing nor holding a finished pallet), and waits for a pick-up while a finished pallet stands on its stand for an A vehicle (W92). Ten seeds are a sample: a late order on another seed or on another platform is possible.

**With 10 % more orders.** The same ten seeds with an order about every 654.5 s (an exponential interarrival of mean 720 / 1.1 s, `--interarrival 654.5454545454545` added to both runs above), the plant as the script sizes it for 720 s (the sizer is not run again, so the counts, the rack and `k` are the script's), under both policies; a run took 119 to 172 s.

| KPI | Reference set's area assignment (the script) | `AssignAtRelease` | Difference [95 % interval] |
|---|---|---|---|
| Orders due, completed | 1,275, 1,275 (117 to 142 due on a seed) | 1,275, 1,275 (117 to 142 due on a seed) | 0 (the same on every seed, no interval) |
| Late orders (difference: of the late share) | 0 on every seed | 0 on every seed | 0.0000 (the same on every seed, no interval) |
| Yard wait, mean | 46 s over 1,263 trucks; 19 to 69 s on a seed | 59 s over 1,266 trucks; 34 to 90 s on a seed | -13.1 s [-28.0, 1.9] |
| Yard wait, largest | 1,073 s; 776 to 1,073 s on a seed | 1,374 s; 660 to 1,374 s on a seed | -110 s [-275, 55] |
| Rack stock, mean (pallets) | 648; 604 to 691 on a seed | 492; 428 to 568 on a seed | +156 [145, 168] |
| Rack stock, largest (pallets) | 913; 811 to 913 on a seed | 854; 711 to 854 on a seed | +91 [71, 112] |
| Charges in the window, fleets A, B, C | 22.3, 32.3, 17.2 (19 to 26, 29 to 36, 16 to 19) | 20.2, 33.4, 17.2 (17 to 24, 30 to 37, 17 to 19) | +2.1 [1.2, 3.0], -1.1 [-2.1, -0.1], +0.0 [-0.5, 0.5] |
| Line idle (share of the window), lines L1, L2, L3, L4 | 0.26, 0.24, 0.27, 0.23 (0.12 to 0.36 on a line and seed) | 0.30, 0.27, 0.26, 0.28 (0.11 to 0.38 on a line and seed) | -0.036 [-0.052, -0.021], -0.036 [-0.063, -0.009], +0.005 [-0.024, 0.033], -0.050 [-0.068, -0.031] |
| Line's wait for a pick-up (share of the window), lines L1, L2, L3, L4 | 0.35, 0.39, 0.40, 0.43 (0.30 to 0.48 on a line and seed) | 0.32, 0.36, 0.39, 0.38 (0.27 to 0.48 on a line and seed) | +0.027 [0.014, 0.040], +0.034 [0.016, 0.051], +0.012 [-0.003, 0.026], +0.050 [0.034, 0.067] |
| Utilisation, fleets A, B, C (least to largest of a seed) | 0.54 to 0.68, 0.55 to 0.66, 0.44 to 0.54 | 0.49 to 0.65, 0.54 to 0.67, 0.44 to 0.54 |  |

With 10 % more orders no order was late on any of the ten seeds under either policy. Under the script the lines were idle less (0.23 to 0.27 of the day on average, against 0.31 to 0.34 at the demand given) and waited longer for a pick-up (0.35 to 0.43 against 0.31 to 0.37), the rack held more, and the yard wait changed little; its shorter yard wait than `AssignAtRelease`'s is not established at this demand (the interval reaches above 0).

**Run it:**

```bash
uv run python examples/plant_realistic.py
```

The block below is the script as it stands. It has no Run button: its run takes about 27 s here and longer in the browser.

```python
"""A realistic plant sized from target utilisations: 1,080 rack slots, 22 vehicles, trucks of 33 pallets."""

from simulatte.intralogistics.plant import (
    DemandConfig,
    DemandSummary,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    plant_controller,
    plant_environment,
    prepare_demand,
    size,
)

HOURS = 4  # the hours observed after the warm-up of 7 h; HOURS = 24 is a full day
SEED = 1

# How the plant is sized. The demand is given (below), and the sizer computes every count that is not given from
# target utilisations: 0.65, 0.55 and 0.40 for fleets A, B and C and 0.45 for the docks, each one step of 0.05 below
# 0.7, 0.6, 0.45 and 0.5, so that the plant has room above its demand. Those are the nominal utilisations of the counts
# once chosen by hand for this plant at an order every 600 s (6, 8 and 8 vehicles and 6 docks: 0.663, 0.591, 0.428 and
# 0.451), each rounded up to the next multiple of 0.05; the sizer gives those counts for them. The lines' target is
# 0.85, the threshold of the sizer's warning (S-42): with the default of 1 the sizer counts 3 lines at a nominal 0.94.
FLEET_TARGETS = {"A": 0.65, "B": 0.55, "C": 0.40}
DOCK_TARGET = 0.45
LINE_TARGET = 0.85

# Vehicles of 1 m/s; fleets A and B lift and lower at 0.5 m/s, fleet C works on the floor.
motion = dict(v_loaded=1, v_unloaded=1, acceleration=0.5, deceleration=0.5, t_pickup_base=4, t_dropoff_base=4)
lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)

config = PlantConfig(
    # 40 SKUs; a truck of 33 pallets about every 12 minutes, due 5 to 6 hours after its order, with an hour to load.
    demand=DemandConfig(
        sku_count=40,
        Q=33,
        composition=Profiles.automatic(),
        order_interarrival_time=Dist.exponential(720),
        order_lead_time=Dist.uniform(5 * 3600, 6 * 3600),
        arrival_deviation=Dist.constant(0),
        loading_time_allowance=3600,
    ),
    # A pallet every 30 s on a line. k is given: production starts 5 h before the appointment, so that the pallets wait
    # in the rack, and the sizer sizes the rack for the stock k holds, about 1,000 slots; k may not exceed the least
    # lead time (S-33). Left to the sizer, k is 28 min and the rack 120 slots in two aisles, which carry every storage
    # and retrieval (a nominal utilisation of 2.06).
    production=ProductionConfig(pallet_production_time=30, k=5 * 3600, line_utilization=LINE_TARGET),
    # The lines, the docks and the vehicles are counted by the sizer against the targets above.
    docks=DockConfig(dock_utilization=DOCK_TARGET),
    # Nine aisles: an aspect ratio of 4 and a search radius of 0 make the sizer choose 4 x 9 modules (1,080 slots)
    # rather than 5 x 7 (1,050). The named policies keep one active mission per rack aisle, so the aisles' nominal
    # utilisation (S-41's aisles) is kept well below 1: 0.66 with nine aisles, 0.80 with seven.
    warehouse=WarehouseConfig(
        warehouse_layout="longitudinal", rack_span_positions=3, n_levels=5, aspect_ratio=4, search_radius=0
    ),
    network=NetworkConfig(),
    fleets=FleetsConfig(
        A=VehicleConfig(**motion, **lift),
        B=VehicleConfig(**motion, **lift),
        C=VehicleConfig(**motion),
        fleet_utilization=FLEET_TARGETS,
        management_AB="separate",
        management_C="shared",
    ),
    # 1 kWh at 0.0001 kWh per metre is 10 km of travel; a charge from empty takes 1,000 s.
    energy=EnergyConfig(battery="active", E_max=1, consumption_by_meter=0.0001, charging_rate=0.001),
    # A warm-up of 7 h: an order's appointment is 5 to 6 h after it and its truck then has an hour to load, so an order
    # issued at the start is due 6 to 7 h later; the window opens at 7 h, once every deadline of those orders has
    # passed, rather than at 6 h, among them.
    run=RunConfig(warm_up=7 * 3600, observation_duration=HOURS * 3600, seed=SEED),
)

# The profiles of the demand, then the sizer: it computes what is not given, the counts and the rack.
config = prepare_demand(config).config
report = size(
    DemandSummary.from_config(config, pallet_shares=demand_shares(config)), Targets.from_config(config), config
)
if not report.warnings:
    print("sizer: no warning")
for warning in report.warnings:  # each warning in full: its path, value, text and rule
    print(f"sizer, {warning}")
config = report.config

# Policies by registry name: the reference set's for area assignment, storage, retrieval, the missions, rest and
# routing; StandardTrafficPolicy and EnergyAware where the reference set names WaitOnly and no charging, for 22
# vehicles with an active battery. An order's retrieval starts 2 x T_B(q) before its appointment, two estimates of it,
# in an area of the dock with the least committed work; the fleets charge by need.
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    charging="EnergyAware",
    traffic="StandardTrafficPolicy",
    routing="ShortestDistanceRouter",
)
env = plant_environment(config)
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()

vehicles = {key: len(fleet.vehicles) for key, fleet in plant.fleets.items()}
print(f"{plant.geometry.capacity} rack slots, {len(plant.lines)} lines, {len(plant.docks)} docks, vehicles {vehicles}")
kpis = {name.split("/")[1]: value for name, value in collectors.plant.scalars().items()}
print(f"t = {env.now:.0f} s; {kpis['orders_due']:.0f} orders due, {kpis['orders_due_completed']:.0f} completed")
if kpis.get("late_share") is None:  # absent when no order due in the window was completed
    print("late share: no order due in the window was completed")
else:
    print(f"late share {kpis['late_share']:.3f}, mean lateness {kpis['lateness_mean']:.0f} s")
if kpis.get("yard_wait_mean") is None:  # absent when no truck left the yard in the window
    print("yard wait: no truck left the yard in the window")
else:
    print(f"yard wait {kpis['yard_wait_mean']:.0f} s on average over {kpis['yard_wait_count']:.0f} trucks")
print(f"rack occupancy {kpis['rack_occupancy_mean']:.0f} pallets on average, {kpis['rack_occupancy_max']:.0f} at most")
for key, fleet in collectors.fleets.items():
    own = {name.split("/")[1]: value for name, value in fleet.scalars().items()}
    print(f"fleet {key}: utilisation {own['utilization']:.2f}, {own['charges']:.0f} charges")
```

**Record it for Studio.** The script records no trace. As in the [mini example](#plant-mini), three lines record the run: a `TraceRecorder` on the environment before `build_plant`, `env.close()` after the run, and the viewer on the file it writes. The block below replaces the script's four lines from `env = plant_environment(config)` to `plant.run()`, with the import at the top of the script.

```python
from simulatte import TraceRecorder

env = plant_environment(config)
TraceRecorder(env, "plant_realistic.simtrace", level="full")  # before the build, to record the whole run
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this
```

```bash
uv run simulatte view plant_realistic.simtrace
```

The viewer needs the `studio` extra. With `HOURS = 4` and `SEED = 1`, the recorded run took 36.5 s here and wrote a trace of 28.2 MB, which `Trace.verify()` and `Trace.check()` accept; a trace grows with `HOURS`.

---

## Feature progression

| Concept | Simple | Intermediate | Advanced | Traffic | Components | Plant |
|---------|--------|--------------|---------|---------|------------|-------|
| Graph construction | `build_simple_system()` | Manual `Node`/`Arc`/`LayoutGraph` | Manual, 16 nodes | Manual, 13 nodes, one-way loops and a siding | Manual, 54 nodes, one-way roads, lay-bys and two-way rows | Generated from the configuration, 124 nodes, two-lane backbones |
| Buffers | 2 (a source and a sink) | 2 | 4 | 4 (a source and a sink per store) | None: a stand, a rack, a staging area and a truck take their place | None: lines with stands, a rack, two staging areas, a dock |
| SKUs | 1 | 3 (varied weight/volume) | 5 | 1 | 1 | 2 |
| Fleet size | 2 | 3 | 5 | 3 | 3 fleets of 2 | 3 fleets of 1 |
| Dispatch slot | `NearestIdle` (default of the builder) | `NearestIdle` | `RoundRobin` | `NearestIdle` | One slot of its own for each fleet | None: slots of the plant (area assignment, storage, retrieval, missions A and B, missions C) |
| Rest slot | `StayInPlace` (default of the builder) | `NearestParking` | `NearestParking` | `NearestParking`, in the siding | `NearestParking`, in a lay-by | `NearestParking` |
| Charging slot | `ThresholdThenFull(0.6)` (default of the builder) | None | `ThresholdThenFull(0.2)` | None | `ThresholdThenFull(0.3)` | `ThresholdThenFull` only with an active battery (inactive here) |
| Battery | 100 units, a charging station | Not a concern | Realistic drain + `ChargingStation` | Not a concern | 1000 units, a charging station for each fleet | Inactive |
| Speed profile | Default | Basic `TrapezoidalProfile` | With battery/load degradation | `TrapezoidalProfile` without battery degradation | `TrapezoidalProfile` without battery degradation | Trapezoidal: 1 m/s, 0.5 m/s² (lift 0.5 m/s) |
| Replenishment | None | None | A process of the example that opens requests | None | A process of the example puts a pallet on the stand | Production lines, one batch for each order and SKU |
| KPIs | None | None | `FleetKPIs` | `TrafficKPIs` | None: counts of concluded missions | `PlantKPIs` (and `FleetKPIs`, `TrafficKPIs`) |
| Time-series | None | 2 plots | 4 plots | None | None | None |
| Order flow | All at once | Staggered batches | Continuous random arrivals | Every 30 s, alternating directions | A pallet every 30 s while the stand is free | Five orders, one every 600 s, as a demand trace |
| Due dates | None | None | Random due dates | None | None | Appointment and deadline of each order |
| Simulation duration | 2 min | 2 hours | 8 hours (full shift) | Until the last order is delivered (~15 min) | 1 hour | 1 hour |
| Traffic control | Free flow | Free flow | Free flow | `ReservationController` + `FastestRouter` | `ReservationController` + `WaitOnly` | `ReservationController` + `WaitOnly` |

The first two plant examples after `plant_warehouse.py`, `plant_reference.py` and `plant_user_policy.py`, build the same plant as its Plant column, with twelve SKUs and orders drawn by the built-in generator (an order about every 600 s, `Q` of 6) instead of five listed ones, the named reference policies in every slot but the retrieval slot of the second (a policy of your own), and the KPIs of `PlantKPIs`. `plant_mini.py` is the same plant with SR-01's own orders (4 pallets of S1 and 2 of S2, every 900 s) and the named policies, and `plant_realistic.py` is a larger plant of its own, which the table does not describe.
