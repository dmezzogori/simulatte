# Batteries and charging

This page switches on the batteries of a plant's vehicles, chooses a charging policy by name, and shows what a
battery that is too small does. After it you can run a plant whose vehicles charge.

You should have done the [tutorial](../tutorial.md).

## Steps

1. **Switch the battery on in the configuration.** Set `energy.battery` to `"active"` and give the three
   values an active battery needs: the capacity `energy.E_max` in kWh, `energy.consumption_by_meter` in kWh per
   metre travelled, and `energy.charging_rate` in kWh per second at a station. The plant already has a charging
   station for each fleet.
2. **Fill the `charging` slot.** With an active battery the slot is required. Two policies have names:

    | Name | It charges a vehicle |
    |---|---|
    | `EnergyAware` | before a mission that its battery does not cover, with a reserve |
    | `ThresholdThenFull` | when it is idle and its level is at or under a threshold, 20 % by default |

3. **Use `StandardTrafficPolicy` for traffic.** Vehicles that go to a station and come back cross the others
   more often, and `WaitOnly` can deadlock two vehicles of one fleet where one leaves its station as the other
   arrives. [The swap of charging and parking](../explanation/traffic.md#the-swap-of-charging-and-parking) draws
   the case, and [Choosing a traffic policy](../explanation/traffic.md#choosing-a-traffic-policy) compares the
   two policies.
4. **Keep `NearestParking` in the `rest` slot.** It moves a vehicle that has charged off its station, so that
   the next one can charge.

The program runs the small reference plant, `sr01_config()`, for four hours with four batteries:

```python { .run }
from simulatte import RunFailure
from simulatte.intralogistics.plant import (
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)


def run(capacity, charging):
    """Four hours of the small reference plant with a battery of `capacity` kWh and the named `charging` policy."""
    config = sr01_config().with_overrides(
        {
            "energy.battery": "active",
            "energy.E_max": capacity,  # kWh
            "energy.consumption_by_meter": 0.0001,  # kWh per metre travelled
            "energy.charging_rate": 0.001,  # kWh per second at a station
            "run.observation_duration": 4 * 3600,
        }
    )
    controller = plant_controller(
        area_assignment="AssignAtRetrievalStart",
        storage="RandomNearestSlot",
        retrieval="FifoPallet",
        missions_ab="OldestRequestNearestVehicle",
        missions_c="ByAssignmentNearestVehicle",
        rest="NearestParking",
        charging=charging,
        traffic="StandardTrafficPolicy",
        routing="ShortestDistanceRouter",
    )
    plant = build_plant(
        plant_environment(config), config, controller=controller, demand=builtin_demand(composer=FixedComposer())
    )
    collectors = plant.attach_kpis()
    try:
        plant.run()
        ended = "completed"
    except RunFailure as failure:
        ended = f"{failure.kind} at {failure.diagnosis.time:.0f} s"
    kpis = collectors.plant.scalars()
    charges = sum(fleet.scalars().get(f"fleet-{key}/charges", 0) for key, fleet in collectors.fleets.items())
    done, due = kpis["coordinator/orders_due_completed"], kpis["coordinator/orders_due"]
    print(f"{capacity} kWh, {charging}: {ended}, {done:.0f} of {due:.0f} orders, {charges:.0f} charges")


run(0.5, "EnergyAware")
run(0.06, "EnergyAware")
run(0.06, "ThresholdThenFull")
run(0.02, "ThresholdThenFull")
try:
    run(0.02, "EnergyAware")
except ValueError:
    print("0.02 kWh, EnergyAware: refused by build_plant, the battery is too small for this plant")
```

```text
0.5 kWh, EnergyAware: completed, 20 of 20 orders, 1 charges
0.06 kWh, EnergyAware: completed, 20 of 20 orders, 43 charges
0.06 kWh, ThresholdThenFull: completed, 20 of 20 orders, 25 charges
0.02 kWh, ThresholdThenFull: battery_depleted at 1263 s, 0 of 0 orders, 0 charges
0.02 kWh, EnergyAware: refused by build_plant, the battery is too small for this plant
```

A battery of 0.5 kWh lasts almost the whole run. One of 0.06 kWh is charged again and again, and the orders are
still completed.

## A battery that is too small

A vehicle whose battery empties fails the run with a `RunFailure` of kind `battery_depleted`. Nothing is
recharged or moved to hide it: the failure is a result about the battery and the policy.

The two named policies treat a small battery differently:

- **`ThresholdThenFull` does not look at the next mission.** A vehicle that is idle just above the threshold
  starts a mission that it may not finish. In the fourth run a battery of 0.02 kWh empties after 1263 s. Size
  the battery so that one mission takes less than the threshold.
- **`EnergyAware` by its name takes its reserve from the plant.** `build_plant` computes the energy of the
  longest way to a station and keeps it in reserve. A battery smaller than that reserve is refused before the
  run with a `ValueError`, as in the last line. A battery whose reserve is more than half of it is accepted
  with a `BatteryWarning`: the vehicles then keep more of each charge in reserve than they work with.

To choose the reserve yourself, build the policy with parameters and pass the object:
`charging=policy("charging", "EnergyAware", reserve=0.3)`. [Charging](../reference/policies.md#charging)
gives the parameters of both policies and the formula of the reserve, and
[Batteries](../reference/known-limits.md#batteries) lists what a small battery can do.

## Read the energy KPIs

Each fleet's collector, `collectors.fleets[key]`, reports `charges`, `energy_consumed` and `energy_charged`,
and the shares of time `time_charging` and `time_charging_wait`, the second being the time spent queueing for a
station. [Fleet and traffic KPIs](../reference/kpis.md#fleet-and-traffic-kpis) defines them.

## A rest slot of your own

If you write the `rest` slot yourself, it must move the vehicles that have charged. A vehicle that has finished
its charge stays on the station and takes no mission until it is sent away, and it is not among
`view.idle_vehicles()`. Find it as the slot below does:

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

This block is the slot alone, not a program: give it to `plant_controller(rest=ParkIdleAndCharged(), ...)` in
the program above. A rest slot that sends only the idle vehicles to parking leaves the stations held, with no
failure: [Detect a standstill](detect-a-standstill.md) shows how to see such a run in its KPIs.
