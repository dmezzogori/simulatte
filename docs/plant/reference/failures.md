# Failures

A plant run that cannot go on fails with a `RunFailure`. This page is the reference for the four kinds of
failure, the fields of the diagnosis each carries, the KPIs of a failed run, and the ways a run can end badly
that are not failures: a standstill, a demand error and an exception.

You need it to read why a run stopped. [Known limits](known-limits.md) says which failures to expect, and when,
and [Diagnose a run failure](../../intralogistics/how-to/diagnose-a-run-failure.md) reads one step by step.

## The kinds

| `failure.kind` | The run fails when |
|---|---|
| `invalid_decision` | a slot's decision breaks a [rule](slots.md#rule-names) |
| `deadlock` | a cycle of blocked vehicles is found that the traffic policy does not resolve |
| `battery_depleted` | a drain would take a battery below zero; [Batteries and charging](../how-to/batteries-and-charging.md) shows how to size and charge one |
| `stalled` | an instant never settles, or a decision round never ends |

`RunFailure` is imported from `simulatte.failures`. It has a `kind`, a `message` and a `diagnosis`. The run stops
at the failure with every resource as it was: nothing is corrected, and no vehicle is moved or recharged.

A long wait is not a deadlock. A wait reported as stuck is counted, in `fleet-<key>/stuck_waits`, and does not
fail the run. Neither does a truck that waits long in the yard behind an absent earlier one.

## The diagnosis

`failure.diagnosis` is a `Diagnosis`:

| Field | Holds |
|---|---|
| `time` | the instant of the failure |
| `vehicles`, `missions`, `positions` | the ids involved |
| `held`, `requested` | for each vehicle involved, the ids of the resources it holds and asks for |
| `slot`, `decision`, `rule`, `inputs` | for an invalid decision, see below |
| `detail` | what else the detector knows, by kind |

### `invalid_decision`

| Field | Holds |
|---|---|
| `slot` | the slot that decided: `area_assignment`, `charging`, `missions_ab`, `missions_c`, `rest`, a helper (`storage`, `retrieval`), or `controller` for a joint controller |
| `decision` | the decision, as text |
| `rule` | the [name of the rule](slots.md#rule-names) it breaks |
| `inputs` | what the view showed that bears on the decision |

The plant adds to `inputs`:

| Key | Holds |
|---|---|
| `type` | `A`, `B` or `C`, for a mission decision |
| `order`, `area` | the order and the area of the decision; a decision about an A mission has no order |
| `residual`, `open_column`, `pick_column`, `drop_position`, `truck`, `dock` | what the view shows of that order |
| `helpers` | each helper slot asked in the round, with its subject and its answers |
| `dedication` | the truck that the decision's vehicle is dedicated to |

### `battery_depleted`

`vehicles` holds the vehicle and `missions` its mission. `detail` holds:

| Key | Holds |
|---|---|
| `cause` | `arc`, `idle`, `empty` or `service` |
| `purpose` | what the vehicle was doing, for example `travel` or `charging` |
| `arc`, `node` | the arc of the drain, as `"A:1->L1"`, and the node; `arc` is `None` for a drain at a node |
| `level`, `needed` | the level before the drain and the energy needed, in kWh |
| `distance`, `route` | the distance of the drain, and the remaining node ids of the route |
| `mission` | the mission's id |

### `deadlock`

| Field | Holds |
|---|---|
| `vehicles` | the vehicles of the blocked cycle, and those that wait only behind it |
| `held`, `requested` | what each holds and asks for |
| `detail["victims_tried"]` | the vehicles that the traffic policy tried to move |

The diagnosis of a deadlock does not list missions, positions or loads. The environment is left as it was, so read
a vehicle's mission and pallet from the vehicle. [Traffic and deadlocks](../explanation/traffic.md) explains the
shapes you can meet.

## An example

The block makes two runs that fail: the small reference plant, `sr01_config()`, with a rest slot that leaves
vehicles on service nodes, and the small reference plant with batteries, `sr02_config()`, with a battery too small
for one mission.

```python { .run }
from simulatte.failures import RunFailure
from simulatte.intralogistics import Stay
from simulatte.intralogistics.plant import (
    REST_TRIGGERS,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
    sr02_config,
)

NAMES = dict(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    traffic="WaitOnly",
    routing="ShortestDistanceRouter",
)


class AlwaysStay:
    """A rest slot that leaves every idle vehicle where it is."""

    listens = REST_TRIGGERS

    def decide(self, view):
        return next((Stay(agv) for agv in view.idle_vehicles()), None)


def run(config, **slots):
    """One run; the failure that ended it, or None, and the plant's KPIs."""
    env = plant_environment(config)
    controller = plant_controller(**(NAMES | slots))
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    collectors = plant.attach_kpis()
    try:
        plant.run()
    except RunFailure as failure:
        return failure, collectors.plant.scalars()
    return None, collectors.plant.scalars()


failure, _ = run(sr01_config(), rest=AlwaysStay())
diagnosis = failure.diagnosis
print(failure.kind, round(diagnosis.time, 1), diagnosis.slot, diagnosis.rule, diagnosis.vehicles)
print(diagnosis.decision)

small = sr02_config().with_overrides(
    {"energy.E_max": 0.002, "energy.initial_charge": 1, "run.warm_up": 300, "run.observation_duration": 3300}
)
failure, kpis = run(small, charging="ThresholdThenFull")
diagnosis = failure.diagnosis
print(failure.kind, round(diagnosis.time, 1), diagnosis.vehicles, diagnosis.missions)
print({key: diagnosis.detail[key] for key in ("cause", "purpose", "arc", "node")})
print(round(kpis["coordinator/observed_duration"], 1), "s observed of", kpis["coordinator/planned_duration"], "planned")
```

```text
invalid_decision 756.9 rest stay_on_service_node ('A-1',)
Stay(agv='A-1')
battery_depleted 639.5 ('A-1',) ('mission-1',)
{'cause': 'arc', 'purpose': 'travel', 'arc': 'A:1->L1', 'node': 'A:1'}
339.5 s observed of 3300.0 planned
```

In the first run the vehicle of fleet A ends its first storage in the rack aisle, a service node, and the rest
slot answers `Stay` there. In the second the battery empties on the way to the line after a warm-up of 300 s, and
the KPIs cover the 339.5 s from the end of the warm-up to the failure.

## KPIs of a failed run

A failed run reports its [KPIs](kpis.md) over the window up to the failure: from `warm_up` to the instant of the
failure, that instant included.

- `observed_duration` is the failure's instant less the warm-up, and is the denominator of every rate and share.
  `planned_duration` keeps the planned window.
- Orders incomplete at the failure are counted as they stand there, not as incomplete at the planned end.
- A run that fails **before the warm-up ends** has an empty window: every KPI with the duration as its denominator
  is absent, `observed_duration` included, every count of `PlantKPIs` is 0, and the fleet collectors report
  nothing.
- A run that fails **at the instant the warm-up ends** has a window of length 0, with the events of that instant
  inside. Its counts are reported, those of open activities included; every KPI with the duration as its
  denominator is absent, and so is the mean time of the open activities.

!!! warning "Never average a failed run with the others"
    The KPIs of a failed run cover a shorter window, so a mean that includes them says nothing. In a loop of your
    own keep only the runs that ended without a failure or an error. An experiment does this for you: it leaves a
    failed replication out of every mean, interval and difference, and lists it apart with its kind and instant.

## A standstill is not a failure

A plant that stops working without a deadlock raises no `RunFailure`: the run ends at its horizon as a
completed run, and an experiment averages its KPIs with those of the good replications. [Standstills](known-limits.md#standstills) lists the known
causes, and [Standstill](kpis.md#standstill) the KPIs that point to one.

Read a replication that these KPIs flag before you average it: open its recording and decide whether it measures
the policy or a defect of it. To exclude such replications, filter the completed ones by these KPIs and compute
the statistics again over those you keep. [Detect a standstill](../how-to/detect-a-standstill.md) has a check
you can copy, for one run and for an experiment.

## What is not a failure

These end the run as themselves, not as a `RunFailure`:

| Ends the run | Raised as |
|---|---|
| an order that breaks a [check at its issue](demand.md#the-checks-at-the-issue) | `DemandError` |
| an invalid configuration | `ConfigError`, before the plant is built |
| required slots left empty, or a slot of the wrong kind | `PreflightError` or `TypeError`, before the plant is built |
| a battery too small for the [reserve that `EnergyAware` derives](policies.md#energyaware-and-its-reserve) | `ValueError`, before the plant is built |
| an exception in your code or in the library, such as a `KeyError` in a slot | that exception |

In an experiment such a replication has no result and no failure kind. It is listed among the replications
without a result, with its error, and no policy is blamed for it.
