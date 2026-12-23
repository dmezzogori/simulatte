# Reference policies

The plant ships a reference policy for every [slot](slots.md), chosen by name from a registry. A first study then
needs no code of its own, and a comparison has a baseline that others can name. This page is the reference for
the registry: each policy, its rule, its parameters and how it breaks ties.

The policies are baselines, not optima. None is selected by default: a slot you do not fill stays empty, and
`build_plant` refuses to build.

## Choosing by name

```python { .run }
from simulatte.intralogistics.plant import REFERENCE_POLICIES, plant_controller, policy

for slot, names in REFERENCE_POLICIES.items():
    print(f"{slot:<16}{', '.join(names)}")

controller = plant_controller(retrieval="FifoPallet", charging=policy("charging", "ThresholdThenFull", threshold=0.3))
print(type(controller.retrieval).__name__, controller.charging.threshold, controller.rest)  # a slot not given is None

for call in (
    lambda: policy("retrieval", "FiFoPallet"),
    lambda: policy("storage", "FifoPallet"),
    lambda: plant_controller(rest="StayInPlace"),
):
    try:
        call()
    except KeyError as error:
        print(error.args[0])
```

```text
area_assignment AssignAtRelease, AssignAtRetrievalStart
storage         RandomFreeSlot, RandomNearestSlot
retrieval       RandomPallet, FifoPallet, NearestPallet, FarthestPallet
missions_ab     OldestRequestNearestVehicle
missions_c      ByAssignmentNearestVehicle
rest            NearestParking
charging        ThresholdThenFull, EnergyAware
traffic         WaitOnly, StandardTrafficPolicy
routing         ShortestDistanceRouter, FastestRouter, CongestionAwareRouter
FifoPallet 0.3 None
policy: the slot 'retrieval' has no policy 'FiFoPallet'; its policies are RandomPallet, FifoPallet, NearestPallet, FarthestPallet
policy: 'FifoPallet' is a policy of the slot 'retrieval', not of 'storage'
policy: the slot 'rest' has no policy 'StayInPlace'; its policies are NearestParking
```

| Name | Does |
|---|---|
| `REFERENCE_POLICIES` | the read-only registry: for each slot, its policies by name. A name is the policy's class name, with no alias |
| `policy(slot, name, **params)` | builds one policy, with its parameters; `KeyError` for an unknown slot or name |
| `plant_controller(area_assignment=, storage=, retrieval=, missions_ab=, missions_c=, rest=, charging=, traffic=, routing=, uses_helpers=True)` | builds a `PlantController`; each slot's argument is a name, built without parameters, or a policy object, and `uses_helpers` is [the controller's](slots.md#the-controller) |

To replace one slot by a policy of your own and keep the others as names, merge the dictionaries:
`plant_controller(**(names | {"retrieval": LowestLevelPallet()}))`.

One instance serves one plant when the policy draws or is `EnergyAware` by its name: a second `build_plant` with
it raises `RuntimeError`.

## The reference set

The reference set is the combination that the examples and the [reference plants](reference-plants.md) are
measured with:

| Slot | Policy |
|---|---|
| `area_assignment` | `AssignAtRetrievalStart` |
| `storage` | `RandomNearestSlot` |
| `retrieval` | `FifoPallet` |
| `missions_ab` | `OldestRequestNearestVehicle` |
| `missions_c` | `ByAssignmentNearestVehicle` |
| `rest` | `NearestParking` |
| `charging` | a charging policy, when the battery is active |
| `traffic` | `WaitOnly` |
| `routing` | `ShortestDistanceRouter` |

`WaitOnly` is in the set so that reference results do not depend on a heuristic that breaks deadlocks. For
larger fleets and for fleets that charge, use `StandardTrafficPolicy`:
[choosing a traffic policy](../explanation/traffic.md#choosing-a-traffic-policy) says why.

## Area assignment

Both policies take the eligible orders by (appointment, sequence), answer one `AssignArea` at a time, and answer
`Wait` until the next order is due for an area. Neither draws.

| Policy | Assigns an order | To |
|---|---|---|
| `AssignAtRelease` | at its release, `appointment − k` | the first free area, by (dock, area) |
| `AssignAtRetrievalStart(margin_factor=1, margin=0)` | when its retrieval must start for it to be staged by its appointment | a free area of the dock with the fewest orders assigned and not departed; the first by (dock, area) |

### `AssignAtRetrievalStart`

The policy gives an order its area at

```text
start     = max(release, appointment − ((1 + margin_factor) × T_B(q) + margin))
T_B(q)    = rounds(q) × t_B
rounds(q) = Σ ceil(min(3, q − 3 × (j − 1)) / N_B)     j = 1 … ceil(q / 3)
t_B       = d_empty / v_unloaded + d_load / v_loaded + t_pickup_base
            + h_max / v_lift_unloaded + h_max / v_descent_loaded + t_dropoff_base
```

`T_B(q)` is a nominal estimate of fleet B's work for the order's `q` pallets. `rounds(q)` is the number of B
missions made one after another when `N_B` vehicles fill each column `j` of three rows together. `t_B` is the time
of one B mission, with the speeds and base times of fleet B and each term at its largest: `d_empty` is the longest
unloaded route from a staging position to a rack slot, `d_load` the longest loaded route back, and `h_max` the
height of the top level.

`margin_factor` adds that many more `T_B(q)`, and `margin` adds seconds. Both are finite numbers of at least 0.
In the small reference plant `T_B(6)` is 394.8 s: an order with its appointment at 1800 s gets its area at
1800 − 2 × 394.8 = 1010.4 s.

What to expect of it, against `AssignAtRelease`:

- **Stock stays in the rack.** Under `AssignAtRelease` an order holds its area from its release, so fleet B takes
  each pallet out of the rack as soon as it is stored, and the stock stands in the staging areas. Under
  `AssignAtRetrievalStart` the pallets wait in the rack until the start.
- **The estimate is not a bound.** It leaves out other orders' retrievals, the A missions, traffic and the
  vehicle's way to its first pallet. An order can be staged after its appointment, and the loading allowance is
  what absorbs that. A larger `margin_factor` or `margin` starts each retrieval earlier, at the cost of less time
  in the rack.
- **It never assigns before the release.** When `(1 + margin_factor) × T_B(q) + margin` reaches `k`, the order is
  assigned at its release, as under `AssignAtRelease`. A plant whose `k` the sizer estimated with the default
  safety factor often meets this: give a larger `k` to let the rack hold more.
- **Trucks are spread over the docks.** A policy that assigns late finds many areas free, and the first free area
  would send order after order to the lowest dock. The dock rule avoids that, and shortens the trucks' wait in the
  yard.

## Storage

A helper slot: the missions policy asks it where a pallet ready on a line goes.

| Policy | Proposes | Ties, draws |
|---|---|---|
| `RandomFreeSlot` | one free, unreserved rack slot, uniformly | stream `policy.storage` |
| `RandomNearestSlot` | one slot, uniformly among the free slots of least nominal time from the pallet's line: the route's length over fleet A's `v_loaded`, plus the level's height over its lifting speed | within 10⁻⁹ s of the least; stream `policy.storage` |

## Retrieval

A helper slot: the missions policy asks it which pallet of a SKU serves an order.

| Policy | Proposes | Ties, draws |
|---|---|---|
| `RandomPallet` | one available pallet of the SKU, uniformly | stream `policy.retrieval` |
| `FifoPallet` | the available pallet that entered the warehouse first | by creation order |
| `NearestPallet` | the available pallet with the shortest loaded route to the order's drop position | within 10⁻⁹ m, by creation order |
| `FarthestPallet` | the one with the longest | within 10⁻⁹ m, by creation order |

## Missions

| Policy | Slot | Rule |
|---|---|---|
| `OldestRequestNearestVehicle` | `missions_ab` | the oldest open request that can be served gets the nearest free vehicle of its fleet |
| `ByAssignmentNearestVehicle` | `missions_c` | the trucks at their docks, in the order of their orders' assignment; the pallets of the pick column by decreasing row; the nearest free C vehicle that the dedication allows |

Both give one mission per answer and queue none. Both keep no memory between questions: what they decide is read
from the view each time. Two vehicles within 10⁻⁹ m of a pallet are a tie, broken by the vehicle's index in its
fleet. Neither draws.

`OldestRequestNearestVehicle` asks the storage and retrieval helpers, so `uses_helpers=False` with it raises
`ValueError`. `ByAssignmentNearestVehicle` asks neither.

### One active mission per row and per aisle

Both policies never give a vehicle a mission whose staging-side position lies in a row
[held for it](view.md#held-rows-and-aisles), and `OldestRequestNearestVehicle` none whose rack slot lies in an
aisle held for it. At most one mission is therefore active in a row or an aisle, and they never send two vehicles
to one. A request that cannot be served is passed over, and the policy is asked again when the row or the aisle
is left.

The view counts a row or an aisle as left from the leaving vehicle's departure. A vehicle with a length holds the
zone a few seconds longer, until its body is out, so a vehicle sent there at that moment can wait briefly
outside.

This is a rule of these policies, not of the plant.
[How vehicles share the floor](../explanation/traffic.md#how-vehicles-share-the-floor) explains what it prevents.

### The order of service

`OldestRequestNearestVehicle` keeps the A and B requests in one queue, ordered by the instant each opened:

| Request | Opens when | Read as |
|---|---|---|
| A, a storage | its pallet is ready on its line | `view.ready_at(pallet)` |
| B, a retrieval | its order is assigned its area | `order.assigned_at` |

Ties go to retrieval first, since it feeds a truck with an appointment, then by the pallet's creation order for A
and by the order's sequence and the SKU's place in its composition for B.

**The aisle reservation.** Within one question, a request passed over because its aisle is held reserves that
aisle against every younger request, of either kind. Without it, a vehicle that has just stored a pallet and
stands in the aisle would keep taking the next storage into that aisle while an older retrieval waits.

The reservation has a cost in a plant with one aisle: the A vehicle leaves the aisle after each mission until the
retrieval has had its turn, so the production line waits longer for its pick-ups, while orders complete sooner.
In a plant with several aisles the cost disappears. The reservation is the method `reserve` of the policy; a
subclass that returns an empty set there serves the queue without it.

## Rest

| Policy | Rule |
|---|---|
| `NearestParking` | sends an idle vehicle to the nearest parking area of its fleet with a free place, and moves a vehicle that has charged off its station |

`NearestParking` is the [rest slot](../../intralogistics/reference/decisions-and-rules.md#rest) of the fleet
layer, the generic intralogistics components that the plant is built from. It breaks ties between vehicles by the
text of the vehicle's id. It decides a vehicle's rest once, when the vehicle ends a mission or a charge. A vehicle
that must move and has no target is kept, and asked again when another vehicle releases what blocks it.

`StayInPlace`, the fleet layer's other rest slot, is not in the registry. Every plant mission ends on a service
node, where a vehicle may not stay, so under congestion that slot never stays in place: it sends the vehicle to
the node that the fleet layer's standard search finds, a parking area of its fleet when one has a place. You may
still pass it as an object. Do not use it under free flow; see
[known limits](known-limits.md#free-flow-with-a-rest-slot-that-stays).

## Charging

| Policy | Charges a vehicle | Parameters |
|---|---|---|
| `ThresholdThenFull` | when it is idle or about to start a queued mission and its level is at most `threshold` of the capacity; at the nearest station it can reach | `threshold=0.2`, `until=1.0` |
| `EnergyAware` | when its level does not cover its next mission and the way to a station, with a margin of `reserve` times the capacity | `reserve`, `until=1.0` |

Both are the fleet layer's [charging slots](../../intralogistics/reference/decisions-and-rules.md#charging), and
both break ties between vehicles by the text of the vehicle's id, so `AB-10` comes before `AB-2`.
[Batteries and charging](../how-to/batteries-and-charging.md) runs a plant with each.

!!! warning "`ThresholdThenFull` does not protect a battery that is small for one mission"
    It does not look at the mission that follows. A vehicle that is idle just above the threshold starts a
    mission that it may not finish, and the run fails with `battery_depleted`. Size the battery so that one
    mission takes less than the threshold, or use `EnergyAware`.

### `EnergyAware` and its reserve

A mission given to a vehicle on a rest or make-way move starts where the move ends, with no charging decision
before it. `EnergyAware` with a reserve of 0 therefore lets a vehicle end mission after mission just above the
energy of its way to a station, until it cannot reach one.

Chosen **by its name**, `EnergyAware` takes a reserve that `build_plant` derives from the plant, so that a
vehicle it leaves uncharged can still reach a station at the next decision point:

```text
reserve = consumption_by_meter × (4 × (D + 2 × W) + 13.6) / E_max
```

`D` is the longest of the shortest routes between two nodes outside the staging rows, and `W` the longest way
from a row's junction to its farthest position, 15.3 m with the default pallet and distances. Between two
charging decisions a vehicle makes at most four travels, each at most `D + 2 × W`, and a C vehicle also travels a
truck's bed, 13.6 m. Read the derived value after the build as `controller.charging.reserve`.

| The derived reserve | `build_plant` |
|---|---|
| is at most half of `until` | builds |
| is above half of `until` | warns with a `BatteryWarning`, then builds: the vehicles keep more of each charge in reserve than they work with |
| is `until` or more | raises `ValueError` and builds nothing: a vehicle charged to `until` would need a charge again |

The warning and the error give the metres with `D`, `W` and the bed, `E_max`, and the least `E_max` that passes.
`BatteryWarning` is a `UserWarning` of its own category, so `warnings.filterwarnings` can silence it or make it
an error.

The three ways to get an `EnergyAware`:

| Written as | Reserve |
|---|---|
| `"EnergyAware"`, or `policy("charging", "EnergyAware")` | derived from the plant |
| `policy("charging", "EnergyAware", reserve=r)` | `r` |
| `EnergyAware()`, the class from `simulatte.intralogistics` | 0, which can empty a battery as described above |

The derived reserve counts the routes of `ShortestDistanceRouter` as planned. A longer route, from another
router or from a reroute of `StandardTrafficPolicy`, is outside it, and a battery too small for one mission
still fails the run. A large reserve sends the vehicles to charge often; pair it with
`StandardTrafficPolicy`, since traffic to and from the stations is where
[vehicles that charge deadlock](../explanation/traffic.md#the-swap-of-charging-and-parking).

## Traffic and routing

| Slot | Policy | Rule |
|---|---|---|
| `traffic` | `WaitOnly` | a blocked vehicle waits; no reroute, no make-way move, no deadlock is broken |
| `traffic` | `StandardTrafficPolicy` | the standard reactions: reroute, make way, give up an unloaded travel, break a deadlock |
| `routing` | `ShortestDistanceRouter` | the shortest route |
| `routing` | `FastestRouter` | the fastest route |
| `routing` | `CongestionAwareRouter` | a route that avoids expected waits, by a heuristic |

These are the fleet layer's policies and routers, and take its parameters:
[the traffic policy](../../intralogistics/reference/traffic.md#the-policy) and
[Routers](../../intralogistics/reference/routing.md) describe them.

## What every reference policy keeps to

- **It reads only what a policy may read**: the view's listed queries and the documented fields of what they
  return. See [what a policy may read](view.md#what-a-policy-may-read).
- **Its answers are valid.** No reference policy ends a run with an invalid decision.
  `benchmarks/plant_policy_safety.py` runs random plants with a name drawn for each slot, and exits with a status
  other than 0 on an invalid decision.
- **A policy that draws** (`RandomFreeSlot`, `RandomNearestSlot`, `RandomPallet`) draws only from the stream that
  `attach` gave it, one `random()` for each question whatever the number of candidates: candidate
  `floor(u × n)`. The draw is made, and left unused, when there is no candidate. The draws of a run therefore
  depend on the questions asked and not on the candidates.
- **Ties** are two values within 10⁻⁹, broken by an index and never by the text of an id: a vehicle's position in
  its fleet, a pallet's creation order, a slot's order in the view, an area's (dock, area). The stock rest
  and charging slots are the exception noted above.
