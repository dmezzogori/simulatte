# Fleet and traffic KPIs

This page defines every KPI of the three fleet collectors: `FleetKPIs`, `TrafficKPIs` and `FleetTimeSeries`.
Use it to know exactly what a number counts and over which window.

Collectors and observation windows in general are described in
[Events and KPIs](../../observe/events-and-kpis.md#attach-a-collector), and
[Read fleet and traffic KPIs](../how-to/read-fleet-and-traffic-kpis.md) reads these in a program.

## Attaching a collector

```python
from simulatte.intralogistics import FleetKPIs, TrafficKPIs

env.configure_kpis(warmup=600)  # the window starts at t = 600
fleet_kpis = FleetKPIs(fleet).attach(env)  # before the run
traffic_kpis = TrafficKPIs(fleet).attach(env)
env.run(until=4200)
print(fleet_kpis.scalars()[f"{fleet.id}/mission_time"])
```

This is an excerpt: it needs a model with a `fleet`.

- A collector is bound to one fleet and takes only the events of that fleet's vehicles and missions. Two
  series of `FleetTimeSeries` are wider; see [FleetTimeSeries](#fleettimeseries).
- Every KPI is keyed `"<fleet id>/<name>"`.
- The **window** starts at the end of the warm-up and ends with the run. After a `RunFailure` it ends at the
  failure, and the KPIs are those up to it.
- Collectors are observers: attaching one changes no draw, no decision and no result of the run.

## FleetKPIs

| KPI | Meaning |
|---|---|
| `time_idle`, `time_unloaded_travel`, `time_loaded_travel`, `time_service`, `time_traffic_wait`, `time_operational_wait`, `time_charging_wait`, `time_charging` | the share, 0 to 1, of the fleet's vehicle-time in each of the eight states. Over a window with a length they sum to 1 |
| `utilization` | the share, 0 to 1, of the fleet's vehicle-time in the utilised states, those of `BUSY_STATES` |
| `missions` | the missions concluded in the window |
| `throughput` | `missions` divided by the length of the window |
| `mission_time` | the mean time from a mission's confirmation to its conclusion |
| `empty_leg_time` | the mean time from a mission's first start to its pallet on the vehicle |
| `loaded_leg_time` | the mean time from the pallet on the vehicle to the conclusion |
| `mission_distance` | the mean distance travelled while a mission is in progress, including the distance of service phases, such as the travel inside a truck |
| `request_wait` | the mean time from a transport request's opening to its closing by a mission of this fleet, over the requests closed in the window |
| `energy_consumed`, `energy_charged` | the sums of the falls and of the rises of the vehicles' battery levels in the window |
| `charges` | the charges started |

- The mission KPIs are over the missions concluded in the window. A mission still in progress at the end, or
  revoked, is not counted.
- `request_wait` drops a request whose mission is later revoked.
- `time_service` includes the phases of a service, the travel inside a truck among them.
- `energy_consumed` includes idle power up to the end of the window. A charge still running adds nothing to
  `energy_charged`: the level rises when the charge ends.
- A change of a battery's level counts whole at the event that reports it. So a vehicle's first event in the window
  carries the whole change since its event before, part of which can precede the window. For a vehicle with no event
  in the window, only the window's own idle power counts.

## TrafficKPIs

| KPI | Meaning |
|---|---|
| `blocked_time` | the time spent in traffic waits, clipped to the window |
| `waits` | the waits started |
| `stuck_waits` | the waits reported stuck |
| `deadlocks_resolved` | the deadlocks that a reaction resolved |
| `deadlocks_unresolved` | the deadlocks that no reaction resolved |
| `reroutes` | the routes that traffic control staged, for a blocked vehicle or in a deadlock |
| `make_way_moves` | the make-way moves of idle vehicles |
| `give_ups` | the unloaded travels of missions given up in traffic. The give-up of a rest or make-way move is not counted |

- A deadlock counts for every fleet with a vehicle in it, and once for each vehicle that reacts to resolve it. The
  event `traffic.deadlock` names the reaction.
- A fleet under `FreeFlowController` reports 0 for each KPI.

## When a KPI is absent

`scalars()` leaves a KPI out when it has no value; it never reports a made-up 0.

| KPI | Reported as 0 | Left out |
|---|---|---|
| the counts: `missions`, `charges`, and every KPI of `TrafficKPIs` | in a window that was observed, when nothing happened | when the run stopped before the warm-up ended, or at a horizon equal to it |
| the means: `mission_time`, `empty_leg_time`, `loaded_leg_time`, `mission_distance`, `request_wait` | never | when nothing was observed: no mission concluded, no request closed |
| `throughput`, the time shares, `utilization` | when their signal is 0 | over a window of length 0 |
| `energy_consumed`, `energy_charged` | over a window with a length and no change | over a window of length 0, and for a fleet without batteries |

A window was observed when it has a length, or when the run ended exactly at the end of the warm-up by a
failure or for lack of events. A run stopped there by `env.run(until=)` has not observed it. So an
experiment's mean of `waits` counts a replication without a wait as 0.

## Counters in the fleet's state

The state of each fleet also counts its traffic from the **start of the run**, with or without a collector:
`waits`, `stuck_waits` and `deadlocks`. A recorded trace shows them at any instant. They differ from the KPIs,
which count from the end of the warm-up, and a deadlock counts once for each fleet with a vehicle in it.

## FleetTimeSeries

`FleetTimeSeries(fleet)` records four series over the whole run and plots them with matplotlib:

| Method | Plots |
|---|---|
| `plot_fleet_utilization()` | the fleet's utilisation so far: at each change of a vehicle's state, the mean over the vehicles of the share of their time, from the start of the run, spent in the utilised states |
| `plot_open_requests()` | the open transport requests of the fleet's coordinator, of all its fleets; empty without a coordinator |
| `plot_throughput()` | the cumulative missions concluded |
| `plot_buffer_fill()` | the fill of every buffer of the environment |

The series are the attributes `fleet_utilization_ts`, `open_requests_ts`, `throughput_ts` and
`buffer_fill_ts`.
