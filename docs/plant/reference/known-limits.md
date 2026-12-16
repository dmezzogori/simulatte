# Known limits

This page lists the limits of the plant that you can meet in a run: what happens, under which conditions, and
what to do about it. Read it before you choose a traffic policy, add vehicles, switch the battery on or write a
policy of your own.

Each limit that rests on a measurement names the script under `benchmarks/` that reproduces it. The scripts need a
checkout of the repository.

| You are about to | Read |
|---|---|
| run more than two vehicles a fleet, or share fleets A and B | [deadlocks under `WaitOnly`](#deadlocks-under-waitonly) |
| switch the battery on | [deadlocks under `WaitOnly`](#deadlocks-under-waitonly), [batteries](#batteries) |
| write a missions policy | [several vehicles to one row or aisle](#a-policy-that-sends-several-vehicles-to-one-row-or-aisle) |
| write a rest slot | [standstills](#standstills) |
| use free flow | [free flow with a rest slot that stays](#free-flow-with-a-rest-slot-that-stays) |
| give vehicles a length | [vehicles with a length](#vehicles-with-a-length) |
| build a transverse warehouse | [two-lane cross aisles](#a-transverse-warehouse-needs-two-lane-cross-aisles) |

## Deadlocks under `WaitOnly`

**What you can meet.** Under `WaitOnly` a blocked vehicle waits and nothing breaks a cycle of waiting vehicles, so
a deadlock fails the run with a `RunFailure` of kind `deadlock`. The reference policies cannot prevent three
shapes, which [Traffic and deadlocks in the plant](../explanation/traffic.md) draws:

| Shape | Needs | Where to expect it |
|---|---|---|
| on a backbone | three or four vehicles on one backbone | plants with more than two vehicles in the fleets that share a backbone; it grows with the fleet |
| the swap of charging and parking | an active battery and two vehicles in one fleet | any such plant, at a low rate for each charge |
| an aisle crossing | routes that cross a rack aisle on the way elsewhere | shared management of A and B in a longitudinal warehouse; internal cross aisles |

The [reference plants](reference-plants.md) as given run to their horizon with the reference set. The small plants
and the load reference plant have too few vehicles on a backbone for the first shape. The transverse reference
plant has four, so the shape can form there, and is rare at that plant's load.

**What to do.** Use `StandardTrafficPolicy` for fleets of more than two vehicles, for fleets that charge, and
under shared management of A and B. Keep `WaitOnly` for the reference plants as given, and where a comparison
must not depend on a heuristic that breaks deadlocks.

**The figure.** A variant of the load reference plant with four vehicles in each fleet, three lines and six
docks deadlocks in every run under `WaitOnly` and in none under `StandardTrafficPolicy`:

```bash
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr04x-drawn --area-assignment AssignAtRelease
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr04x-drawn --area-assignment AssignAtRelease --traffic standard
```

The families `sr04-battery` and `sr04-shared` of the same script show the other two shapes, each in a small share
of their runs.

**`StandardTrafficPolicy` is not a guarantee.** It resolves the deadlocks of those three families, at a price in
run time where it acts. It does not resolve every case:

- a battery so small that the vehicles spend most of their time going to charge can still deadlock under it; see
  [batteries](#batteries);
- a vehicle interrupted on a rest move, which waits on the junction of the row its new mission enters, refuses
  every reaction while it waits. A deadlock in which it is the only vehicle that could give way fails the run.

A replication that fails is reported apart by an experiment and never averaged.

## A policy that sends several vehicles to one row or aisle

**What you can meet.** The plant admits one vehicle in a staging row and in a rack aisle, and makes the others
wait outside. It does not stop a policy from sending several vehicles to the same row or aisle. The waiters then
stand on the node that the vehicle inside needs to leave by, and under `WaitOnly` the run deadlocks.

Two cases are known:

- **Fleet C at a dock with one staging area.** With `staging_areas_by_dock = 1` the dock stands at the height of
  its area's middle row, so a C vehicle that waits for that row waits on the dock's node, which holds one
  vehicle. The vehicle in the row, loaded for the same truck, needs that node. Two C vehicles are enough.
- **Fleets A and B queuing for one aisle.** Waiters fill the backbone node at the aisle's end.

**What to do.** Keep the rule of the reference mission policies: give a vehicle no mission whose staging-side
position lies in a row of `view.held_rows(agv)`, and none whose rack slot lies in an aisle of
`view.held_aisles(agv)`. Pass over such a request; your slot is asked again at `ROW_LEFT` and `AISLE_LEFT`.
[Held rows and aisles](view.md#held-rows-and-aisles) defines the two queries.

Serve the oldest request first whatever its fleet: a policy that always serves storage before retrieval, or the
reverse, starves the other in a plant with one aisle.

## Standstills

**What you can meet.** A plant can stop for good and still end its run as completed, with no failure and no
warning. Its KPIs are those of a plant that stopped. The known causes:

- **A rest slot that does not move charged vehicles.** A vehicle that has finished its charge stays on its
  station, holding the place, and takes no mission until it leaves. It is not in `view.idle_vehicles()`, so a
  rest slot that only sends idle vehicles to park never moves it. A vehicle that queues for the station then
  waits for good.
- **A stuck wait that stays open**: a vehicle waits behind an idle one that nothing will move.
- **A slot that is never asked again**, because it does not listen to the trigger that would change its answer.

**What to do.**

- Use `NearestParking`, which moves charged vehicles. In a rest slot of your own, look among the fleet's
  vehicles for those that are `IDLE`, for which `view.charging(agv)` is true and that stand on a station of the
  fleet, and send them to park. Fleets A and B may charge at either of stations A and B.
- Check every run for a standstill before you average it, with the [standstill KPIs](kpis.md#standstill).
  [Detect a standstill](../how-to/detect-a-standstill.md) has a check you can copy.
- List in `listens` every trigger that can change your slot's answer;
  [changes that raise no trigger](slots.md#changes-that-raise-no-trigger) lists the four exceptions.

## Free flow with a rest slot that stays

**What you can meet.** Under free flow the [service-node rule](fixed-rules.md#free-flow) is not checked, so a
`Stay` on a service node is accepted and the fleet layer's `StayInPlace` leaves a vehicle where its mission
ended. A vehicle that rests in a rack aisle holds it in `view.held_aisles` for good. A missions policy that keeps
one active mission in an aisle then stops serving that aisle.

In the small reference plant, with one aisle, the whole plant stops: storage fills the rack's 24 slots, no
retrieval or loading mission is given, and no order completes. The run ends at its horizon with no failure.

**What to do.** Use `NearestParking` under free flow too. Do not answer `Stay` for a vehicle on a service node,
whether or not the rule is checked.

## Batteries

| What you can meet | When | What to do |
|---|---|---|
| `battery_depleted` in the middle of a mission | `ThresholdThenFull` with a battery of which one mission takes more than the threshold | size the battery for the longest mission, raise the threshold, or use `EnergyAware` |
| `battery_depleted` after many missions | `EnergyAware()` built as an object, whose reserve is 0 | choose it by its name, `"EnergyAware"`, so that it takes [the reserve derived from the plant](policies.md#energyaware-and-its-reserve) |
| `ValueError` from `build_plant` | `EnergyAware` by its name with a battery too small for the derived reserve | give a larger `E_max`; the message gives the least that passes |
| `BatteryWarning`, then deadlocks even under `StandardTrafficPolicy` | the derived reserve is above half of `until`: vehicles charge after a few missions each | give at least the `E_max` that the warning names |
| the swap deadlock | two vehicles of a fleet that charge, under `WaitOnly` | use `StandardTrafficPolicy` |

A battery that only passes the check of `build_plant` is not a size to run at: the vehicles then travel to
their stations more than they work, and the traffic at the stations deadlocks.

The plant makes no energy plan of its own: no rule checks, before a mission, that the battery covers it.
[Batteries and charging](../how-to/batteries-and-charging.md) runs a plant with batteries of four sizes and shows
the first and the third row of the table.

## Vehicles with a length

**What you can meet.** The reference plants use point vehicles. A plant with a positive `vehicle_length` builds,
but its runs are not verified. A vehicle with a body can break two assumptions of the network, and the plant
checks neither:

- **A vehicle longer than a row's entrance.** A row's first position is 3.3 m from its junction with the default
  distances and pallet: half of `d_2` or `d_3`, plus the margin and half a pallet. A vehicle whose length plus
  `min_gap` exceeds that holds the junction through its whole service at the first column.
- **A vehicle longer than the last leg of a rest move.** The two halves of a backbone's base, and the last leg
  of the path to a parking area and to a charging station, are 1 m long; [geometry](geometry.md#the-network)
  gives the paths. A longer vehicle that rests there leaves its tail on the node that a waiting vehicle needs,
  and the vehicles behind it stand as a stuck wait to the horizon.

**What to do.** Keep `vehicle_length` and `min_gap` at 0, or compare `vehicle_length + min_gap` with those two
lengths and check the run for [standstills](kpis.md#standstill).

With point vehicles, two vehicles pass on a two-lane backbone at no cost in room or time. The runs therefore do
not show what passing costs.

## A transverse warehouse needs two-lane cross aisles

**What you can meet.** In a transverse warehouse a vehicle held out of a rack aisle waits on an end aisle. With
`network.cross_aisle_capacity` 1 the end aisles hold one vehicle, and the waiting vehicles can deadlock under
`WaitOnly`.

**What to do.** Keep the default of 2. `validate` warns about 1 under congestion and does not refuse it.

## Demand across platforms

A seed's drawn demand is the same on every interpreter on one platform and can differ between platforms. Record
a [demand trace](demand.md#the-demand-trace) on one machine and replay it on the other, and name the trace's hash
in what you publish.

## The sizer

The sizer's counts are [nominal estimates](sizing.md), not predictions. A sized plant can be late, and a plant
whose rack has few aisles can fall behind however many vehicles it has. Simulate before you rely on a count, as
[Size a plant](../how-to/size-a-plant.md) does.

## Fleets of ten or more vehicles

`NearestParking`, `ThresholdThenFull` and `EnergyAware` break ties between vehicles by the text of the vehicle's
id, so `AB-10` comes before `AB-2`. Results stay reproducible; the order is only not the numeric one.
