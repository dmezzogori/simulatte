# KPIs

`plant.attach_kpis()` attaches the plant's KPI collectors. This page is the reference for every KPI they report:
its name, unit, definition and window, and for the KPIs that show a plant that stood still.

You need a plant that you can run; the [overview](../../guides/plant.md) builds one.

## Attaching and reading

```python
collectors = plant.attach_kpis()  # before the run
plant.run()
print(collectors.plant.scalars()["coordinator/orders_due_completed"])
print(collectors.fleets["A"].scalars()["fleet-A/utilization"])
print(collectors.traffic["A"].scalars()["fleet-A/waits"])
```

The excerpt assumes a `plant` returned by `build_plant`. `attach_kpis()` returns a `PlantCollectors`:

| Field | Collector | Keys |
|---|---|---|
| `plant` | `PlantKPIs`, on the coordinator | `coordinator/<name>` |
| `fleets[key]` | the fleet layer's `FleetKPIs` of each fleet | `fleet-<key>/<name>` |
| `traffic[key]` | the fleet layer's `TrafficKPIs` of each fleet | `fleet-<key>/<name>` |

The fleet keys are `A`, `B` and `C`, or `AB` and `C` under shared management of A and B.

| `attach_kpis()` raises | When |
|---|---|
| `RuntimeError` | the environment is already activated: KPIs attached then would miss the start of the window |
| `ValueError` | a collector of the environment already produces one of these KPIs |

In both cases nothing is attached. Collectors are observers: attaching them changes no draw, decision or digest.

## The window

KPIs are measured over the window from `t_0 = warm_up` to `t_1 = t_0 + observation_duration`. An event at `t_0`
is inside, and events at `t_1` are not processed. Nothing is emptied or restarted at `t_0`.

- The part of an activity inside the window is clipped to it.
- An activity still open at `t_1` is counted in a separate "open" KPI, never as complete.
- In `PlantKPIs` a mean over no observation is **absent** from the scalars, and its count is present and 0.
- After a [failure](failures.md#kpis-of-a-failed-run) the window ends at the failure.

**Orders due.** Many order KPIs are over the orders **due in the window**: those whose deadline is in it, whatever
their issue time. Such an order is completed when its truck leaves before `t_1`.

## Orders

| KPI | Unit | Definition |
|---|---|---|
| `planned_duration` | s | `observation_duration` |
| `observed_duration` | s | the window actually observed; absent when it is not positive |
| `orders_due` | orders | the orders due in the window |
| `orders_due_completed`, `orders_incomplete` | orders | of the orders due, those completed and those not |
| `incomplete_share` | fraction | `orders_incomplete / orders_due` |
| `orders_completed` | orders | every order completed in the window, whatever its deadline |
| `lateness_mean`, `lateness_max` | s | `max(0, loading_end − deadline)`, over the completed orders due |
| `late_share` | fraction | the completed orders due with positive lateness, over `orders_due_completed` |
| `overdue_count` | orders | the incomplete orders due that are past their deadline at the window's end |
| `overdue_delay_mean`, `overdue_delay_max` | s | the window's end less the deadline, over the overdue orders: a minimum delay, never a final one |
| `backlog_past_deadline`, `backlog_not_past_deadline` | orders | every issued order not completed at the window's end, by whether its deadline has passed; orders due outside the window included |

`orders_due_completed` and `orders_completed` count different things. The first counts only orders whose deadline
is in the window. The second counts an order completed in the window whose deadline is after it, and leaves out
an order due in the window that was completed during the warm-up.

## Trucks and docks

| KPI | Unit | Definition |
|---|---|---|
| `yard_wait_count`, `yard_wait_mean` | trucks, s | the waits in the yard that ended in the window: admission less actual arrival |
| `yard_wait_open_count`, `yard_wait_open_mean` | trucks, s | the trucks in the yard at the window's end, with their waits so far |
| `dock_stay_count`, `dock_stay_mean` | trucks, s | the stays at a dock that ended in the window: departure less admission |
| `dock_stay_open_count`, `dock_stay_open_mean` | trucks, s | the trucks at a dock at the window's end, with their stays so far |
| `truck_throughput` | 1/s | the trucks departed in the window, over `observed_duration` |
| `pallet_throughput` | 1/s | the pallets dropped into trucks in the window, over `observed_duration` |
| `dock_utilization` | fraction | the time the docks are occupied, over `N_docks × observed_duration` |

The throughputs are not limited to the orders due.

## Racks, staging areas and lines

| KPI | Unit | Definition |
|---|---|---|
| `rack_occupancy_mean`, `rack_occupancy_max` | pallets | the time-weighted pallets in the racks, and their maximum; a pallet counts until its pick-up ends |
| `rack_occupancy_relative` | fraction | the mean over the number of rack slots |
| `rack_free_mean`, `rack_reserved_mean` | slots | the time-weighted free slots, and the slots reserved for a drop-off |
| `staging_pallets_mean` | pallets | the time-weighted pallets in all staging areas |
| `staging_assigned_share` | fraction | the mean over the areas of their share of time assigned to an order |
| `staging_assigned_empty_share` | fraction | the same for time assigned and empty |
| `<area id>:pallets_mean`, `<area id>:assigned_share`, `<area id>:assigned_empty_share` | pallets, fraction | the same for one area, for example `area-0.0:pallets_mean` |
| `pickup_wait_share` | fraction | the mean over the lines of the share below |
| `<line id>:pickup_wait_share` | fraction | the share of the window in which a finished pallet stands on the line's stand waiting for its pick-up, for example `line-L1:pickup_wait_share` |

A line produces nothing while a finished pallet waits on its stand, so `pickup_wait_share` times
`observed_duration` is the time the line is held up by fleet A.

## Missions

`<t>` is `a`, `b` or `c`, the type of the mission.

| KPI | Unit | Definition |
|---|---|---|
| `<t>_missions` | missions | the missions of that type concluded in the window |
| `<t>_mission_time_mean` | s | from confirmation to conclusion |
| `<t>_active_time_mean` | s | from the first start to conclusion |
| `<t>_loaded_distance_mean`, `<t>_unloaded_distance_mean` | m | the distance with and without the pallet on board, the truck bed included |
| `<t>_service_time_mean` | s | the time in service, without the travel inside a truck |
| `<t>_open_missions`, `<t>_open_partial_mean` | missions, s | the missions started and not concluded at the window's end, with their time since the first start |
| `operational_occupancy` | fraction | over all vehicles: the time with a started mission, its waits included, over `N × observed_duration` |
| `productive_activity` | fraction | over all vehicles: the time travelling or in service for a mission in progress, over `N × observed_duration` |
| `<fleet key>:operational_occupancy`, `<fleet key>:productive_activity` | fraction | the same for one fleet, for example `A:operational_occupancy` |

A mission that gives up its travel and starts again keeps its first start, so the retry delay is part of its
active time. A revoked mission is not counted. A queue of confirmed missions alone is not activity.

## Standstill

Two KPIs are measured at the window's end, to show a plant that stopped without failing:

| KPI | Unit | Definition |
|---|---|---|
| `traffic_wait_open_max` | s | the age of the oldest traffic wait still open at the window's end, clipped to the window; 0 when none is open |
| `time_since_last_mission` | s | the window's end less the conclusion of the last mission concluded in it; the window's length when none was |

A run can stand still to its horizon and end as a completed run: a vehicle waits behind another that nothing will
move, or the policies give no more missions. Its KPIs are those of a plant that stopped, and a mean over
replications includes them. Read these KPIs before you average:

| Sign | Read with |
|---|---|
| `fleet-<key>/stuck_waits` above 0 and `traffic_wait_open_max` above 0 | a wait was reported stuck and a wait is open at the end |
| `traffic_wait_open_max` large | a wait has been open for that long |
| `time_since_last_mission` large **and** work pending | no mission concluded for that long while `orders_incomplete`, `backlog_past_deadline` or `yard_wait_open_count` is above 0 |

!!! warning "A long time since the last mission is not enough"
    A plant with no order to serve concludes no mission either, so `time_since_last_mission` is large in a lull
    of the demand. Count it as a standstill only while work is pending.

`time_since_last_mission` pools the three mission types. It grows only when no mission of any type concludes, so
also read `b_missions` and `c_missions`: a plant whose retrieval has stopped may still conclude A missions until
its rack is full.

The KPIs cannot tell a stuck wait that cleared from one that lasted, when another wait is open at the end. The
trace of the replication can. [Failures](failures.md#a-standstill-is-not-a-failure) says what to do with such a
replication.

## Fleet and traffic KPIs

`FleetKPIs` reports, for each fleet under `fleet-<key>/`:

| KPI | Definition |
|---|---|
| `time_idle`, `time_unloaded_travel`, `time_loaded_travel`, `time_service`, `time_traffic_wait`, `time_operational_wait`, `time_charging_wait`, `time_charging` | the shares of the fleet's vehicle time in the eight exclusive states; they sum to 1 |
| `utilization` | the share of vehicle time in a busy state |
| `missions`, `throughput` | the missions concluded, and their rate |
| `mission_time`, `empty_leg_time`, `loaded_leg_time`, `mission_distance` | means over the missions concluded |
| `charges`, `energy_consumed`, `energy_charged` | the charges, and the energy in kWh; the two energies only with an active battery |

`TrafficKPIs` reports `waits`, `blocked_time`, `stuck_waits`, `deadlocks_resolved`, `deadlocks_unresolved`,
`reroutes`, `make_way_moves` and `give_ups`. The [intralogistics guide](../../guides/intralogistics.md#fleet-kpis)
defines each of them.

**A count is 0, never absent, for a window that was observed.** The traffic KPIs and `missions` and `charges` are
reported in every run that reaches the end of the warm-up, so their mean over replications counts a replication
without a wait as 0. A mean over no observation, such as `mission_time` with no mission concluded, stays absent.

**Two definitions of service time.** `FleetKPIs` reports a vehicle's time by state, and the state stays `service`
through a whole truck service, so fleet C's `time_service` includes the travel into and out of the truck.
`PlantKPIs` splits a mission by phase and counts the travel inside a truck apart from the drop-off, so
`c_service_time_mean` leaves it out. The two differ by the time on the truck bed.

## Which KPIs separate policies

In a plant with spare capacity every order due is completed on time whatever the policy, so `orders_due_completed`,
`late_share` and `lateness_mean` do not tell policies apart. The [load plant](reference-plants.md#the-load-plant)
is such a plant. Compare policies there on:

- the mission times, `a_mission_time_mean`, `b_mission_time_mean` and `c_mission_time_mean`;
- the lines' wait for a pick-up, `pickup_wait_share`;
- the vehicle time by state of each fleet, with `utilization`;
- the trucks' wait in the yard, `yard_wait_mean`;
- the rack's stock, `rack_occupancy_mean`;
- with an active battery, `energy_consumed` and `energy_charged`.

To make service itself differ between policies, size a plant with target utilisations near 1.

## Orders and trucks in a recording

Orders and trucks in the yard are plain objects, not entities. The coordinator, the entity `coordinator`, records
them in its state, so a recording shows them at every instant:
`Trace.open(path).state_at(cursor)["coordinator"]`.

| Key of the state | Holds |
|---|---|
| `yard` | the trucks waiting for a dock, each as `{order, arrival}`, by arrival |
| `orders` | the open orders by id |
| `completed`, `completed_late` | the orders completed since the start of the run, warm-up included, and those of them completed after their deadline |

Each open order holds its `state` (the furthest of `issued`, `released`, `assigned`, `in_yard` and `at_dock`),
`appointment`, `deadline`, `release`, `quantity`, the pallets `staged` and `loaded` so far, `area`, `dock`,
`area_freed`, `truck_arrival` and `truck`. An order leaves `orders` at its completion.

Only what has happened is recorded: a truck's arrival is absent until the truck reaches the yard. A deadline has
no event, so an open order is late when the time of the frame is past its deadline.

`completed` and `completed_late` are not KPIs: they count from the start of the run, not over the window.
Studio draws the yard and the orders from this state; see [Reading the map](../../studio/reading-the-map.md).
