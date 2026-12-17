# Example: a policy of your own in every slot

This script runs the small reference plant with no named policy for its decisions: area assignment, storage,
retrieval and both missions slots are written in the script. Read it when you write a missions slot, which is
the longest kind of policy. [Write a decision slot](../how-to/write-a-decision-slot.md) explains the parts
first.

**File:** [`examples/plant_warehouse.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_warehouse.py)

## What it shows

- **The configuration written out.** `sr01()` builds, field by field, the configuration that `sr01_config()`
  returns. The script writes it to a JSON file and reads it back, as an experiment does.
- **The sizer as a check.** `size` computes the counts from the demand, and they equal the ones given.
- **Five policies.** `AssignWhenReleasable` (area assignment), `NearestSlots` (storage), `OldestPallets`
  (retrieval), `StoreThenRetrieve` (missions of fleets A and B) and `LoadNextPallet` (missions of fleet C).
- **The two rules a missions slot should keep.** Each missions slot passes over a pallet whose rack aisle or
  staging row is held for the vehicle: `view.held_aisles(agv)` and `view.held_rows(agv)`.
- **A demand trace.** The five orders are a `DemandTrace`, so the run calls no generator.

## Run it

```bash
python examples/plant_warehouse.py
```

```text
The small reference plant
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

Three of the five orders are complete after an hour. The 30 missions of fleet A and the 30 of fleet B are the
30 pallets of the five orders, all produced and retrieved by the end; the 18 of fleet C are the pallets of the
three trucks that were loaded. The hash of the demand trace is the same on every machine, since the orders
are listed and not drawn.

## The script

```python { .run }
r"""The plant warehouse model: a configuration, the sizer, a policy of your own for every slot, a demand trace.

The plant is the finished-goods warehouse of a production plant: production lines, a block of multi-level racks,
staging areas of three rows, docks with trucks and three fleets of vehicles (A from the lines into the racks, B from the
racks into the staging areas, C from the staging areas into the trucks). The library fixes the physical rules and the
network; every decision they leave open belongs to a slot that you fill. This script is the small reference
plant: one line, one dock with two staging areas, one vehicle in each fleet and five orders of six pallets.

1. The configuration is written to a JSON file and read back, as an experiment declares it as an input file.
2. The sizer computes the counts that the configuration gives by hand, from the demand, as a check.
3. The controller fills every slot: area assignment, storage, retrieval and the missions of fleets A and B and of fleet
   C are written here; rest and charging are the stock slots of the fleet layer; traffic is ``WaitOnly`` and routing
   ``ShortestDistanceRouter``. Charging is asked for only when the configuration has an active battery.
4. The five orders are a ``DemandTrace``, so the run calls no generator and its orders are identified by a hash.
5. The plant's KPIs are attached before the run, which stops at 3600 s.

The policies are written for this plant and are not the reference policies. They keep the two rules of the reference
policies that a plant under ``WaitOnly`` needs: at most one active mission in a staging row, for fleet B and fleet C
alike, and at most one in a rack aisle. Each fleet has one vehicle here, but the rules are what keeps the policies sound
when you add vehicles: without the row rule two C vehicles can deadlock at a dock with one staging area (see "Known
limits" in the plant's reference pages).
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


def sr01() -> PlantConfig:
    """The small reference plant, written out: a longitudinal warehouse of 2 x 1 modules, every count given by hand."""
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
        # The plant uses the environment's seed, never run.seed (a replication's seed is the environment's).
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


def five_orders() -> DemandTrace:
    """The orders: one every 600 s from 600 s, each of 4 pallets of S1 and 2 of S2, the truck due 1200 s after the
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

        # The sizer computes, from the demand, the counts that the configuration gives by hand (here the same ones).
        counts = ("production.N_lines", "docks.N_docks", "warehouse.N_x", "warehouse.N_y", "fleets.N_A", "fleets.N_B")
        base = config.with_overrides(dict.fromkeys((*counts, "fleets.N_C"), None))
        report = size(DemandSummary.from_config(base), Targets.from_config(base), base)
        assert report.ok and report.config is not None
        same = all(report.config.get(path) == config.get(path) for path in (*counts, "fleets.N_C"))
        utilization = ", ".join(f"{key} {float(value):.2f}" for key, value in report.utilizations.items())
        print("The small reference plant")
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
