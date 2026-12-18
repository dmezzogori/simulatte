# Example: one policy of your own, on a replayed demand

This script compares a named retrieval policy with one written in the script, on exactly the same orders. The
first run records its orders in a demand trace and the second replays it. Read it for the pattern of a fair
comparison in a single script. The [tutorial](../tutorial.md) builds the same idea step by step and carries it
on to replications.

**File:** [`examples/plant_user_policy.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_user_policy.py)

## What it shows

- **A retrieval policy.** `LowestLevelPallet` answers the pallets of a SKU, the one on the lowest rack level
  first. It reads the plant only through the view.
- **One slot replaced.** `controller(retrieval=LowestLevelPallet())` keeps every other named policy.
- **A demand trace written and replayed.** `plant.demand_trace.write(path)` after the first run,
  `DemandTrace.read(path)` as the `demand` of the second. The two hashes are equal.
- **KPIs side by side.**

## Run it

```bash
python examples/plant_user_policy.py
```

```text
The small reference plant, retrieval by FifoPallet and by LowestLevelPallet, one demand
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

The two columns hardly differ. One run of each policy is one sample, and a difference of 0.4 s in the mean
lateness cannot be told from chance: the tutorial's [last step](../tutorial.md#5-compare-over-replications)
shows how to settle it. The figures can differ on another platform, where the drawn orders can differ; the two
hashes are equal to each other everywhere.

## The script

```python { .run }
r"""A reference plant with one slot of your own, and a demand trace that makes the comparison fair.

The plant and its demand are those of ``examples/plant_reference.py``: the small reference plant with orders drawn from
four automatic profiles over twelve SKUs, and the reference set of named policies in every slot. Here one slot,
retrieval, is replaced by a policy written in this script, ``LowestLevelPallet``: of the pallets that a SKU has in the
racks, the one on the lowest level, ties by the time it entered the warehouse. It reads the plant only through the
view's queries.

1. The first run uses the registry's retrieval policy, ``FifoPallet``, and the built-in demand. The orders it issues are
   written to a demand trace.
2. The second run uses ``LowestLevelPallet`` and replays that trace. It calls no generator, so its orders are the first
   run's orders, whatever the interpreter or the machine, and the two traces have the same hash. A difference between
   the two runs is the effect of the policy and of nothing in the demand.
3. The KPIs of the two runs are printed side by side. The runs last three hours: in the first hour the racks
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
    print("The small reference plant, retrieval by FifoPallet and by LowestLevelPallet, one demand")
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
