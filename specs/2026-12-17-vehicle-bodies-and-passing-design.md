# Vehicle bodies, a passing cost and two-lane drawing

Issues #115 and #116. Status: draft, awaiting Davide's approval.

"(call)" marks a choice Davide did not make himself. Those shown to him in the conversation were accepted there; the
rest are listed for his review in "Calls to check".

## Intent

In the plant of 0.19.0 vehicles are points, and two vehicles that meet on a two-lane backbone pass at full speed at no
cost. The map then draws them through each other. Davide, on first use: "bodyless agvs are pretty unrealistic", and
"there is no simulated slowdown of their mission, where in reality there would be". A first-time user of Studio reads
the drawing as a collision that the simulator missed.

The aim is a plausible and documented penalty, not a validated physical model of passing. Researchers must be able to
turn the penalty off.

## Goals

1. The reference plants run with vehicles that have a body, verified to their horizons.
2. Passing on a two-lane arc costs time, through an optional parameter.
3. The map shows two-lane traffic as two lanes.

## Non-goals

- Two real tracks, lateral moves, steering, or collision checks that use the width.
- Routers, travel estimates, the sizer or energy reserves that anticipate passing. They ignore it, as they ignore
  waits.
- KPIs or events that count passes.
- Different vehicles for different fleets in the reference plants. One type "for now".

## What would make it a failure

- A plant or network that sets none of the new values gives different results from today.
- The penalty cannot be turned off, or turning it off leaves a trace in the results.
- The penalty causes a run to fail because a vehicle cannot brake in time.

## Approaches

**Passing cost.**

1. *Slow while passing* (chosen by Davide). A vehicle granted a passing arc that an oncoming vehicle already holds
   crosses it at a reduced speed. It costs time only where vehicles meet. It changes the travel code.
2. *A permanent speed limit on two-lane arcs.* Supported today by `Arc.speed_limit`, but it slows a vehicle on an empty
   backbone, so it does not measure passing, and it moves the small plant's chronologies.

Dropped: two real tracks (new network and node ids, more than a plausible penalty needs) and a fixed stop per pass
(adds standing vehicles on the backbone, where the deadlocks form).

**Map.** Vehicles always keep to the right half of a two-lane arc (chosen by Davide). Shifting only when two vehicles
meet would make them jump sideways.

## Part 1: the passing cost

### Rule

With a passing speed `s` set, when the controller grants a claim that contains a segment declared `passing=True`, and
another vehicle holds that segment in the opposite direction at that moment, the claiming vehicle crosses that
segment at no more than `s`.

- The decision is taken once, at the grant, and travels with the grant. Holdings that change later, also within the
  same instant, do not change it.
- The vehicle granted second pays. The first keeps its speed. Over several arcs each of two vehicles can be second on
  some of them.
- A holder counts whether it is moving or standing, and while its tail is still on the segment.
- The cap applies to that one crossing. It ends with the crossing, or when the claim is given up or the route is
  replaced; a new claim is judged again.
- The cap never raises a speed: it is the minimum of `s`, the arc's own limit and the vehicle's speed.
- It applies to kinematic profiles (as the cap of that arc in the run's plan) and to profiles without limits (as the
  `speed_limit` given to `travel_time` and to the motion description).

Braking is always feasible. Before the grant the vehicle's plan ends at rest at the last node it holds, so it can enter
the newly granted arc at any speed. The implementation must keep this property: the cap may only affect arcs
beyond the horizon in force before the grant.

### Interface

- `ReservationController(passing_speed: float | None = None)`. `None`, the default, turns the rule off. A given value
  is positive and finite, else `ValueError`.
- `FreeFlowController` has no such parameter: nothing is held, so nothing is passed.
- Plant: `network.passing_speed`, a real above 0, in m/s, optional. Absent or `None` means off, and no default fills
  it. It can be overridden and swept like any other parameter. With `network.congestion` false it has no effect, which
  the reference page states.
- It covers every arc declared passing: backbones, internal cross aisles, and the end aisles of a transverse warehouse.
- The recorded motion already carries the actual duration and profile, so the trace format does not change.

## Part 2: bodies in the plant

### Configuration

- New `fleets.<f>.vehicle_width`, a real at least 0, in metres, optional. It is passed to `AGVType.width` and is used
  for drawing only. Absent, the width stays half the length, as today. Under shared management A and B must agree on
  it; a width given for one and absent for the other is a disagreement too, since the shared fleet takes A's.
- The defaults of `vehicle_length` and `min_gap` stay 0.

### Reference plants

The five configurations change in place; there are no variants beside them.

| | Value |
|---|---|
| `vehicle_length` | 2.0 m |
| `vehicle_width` | 0.8 m |
| `min_gap` | 0.5 m |
| `network.passing_speed` | 0.5 m/s |

The same values go into the example scripts that build their own plant. Width 0.8 m is the pitch of the staging
rows. Length plus gap is 2.5 m: below the 3.3 m from a row's junction to its first position, and exactly the 2.5 m from
a line or a dock to its junction, so the vehicle clears that junction as it arrives, with no margin.

The small plant should not change in time: no two of its vehicles share a backbone. This is an expectation to be
tested event by event against the two hand-derived chronologies. If an event moves, its new time is derived by hand
from the rules; it is not copied from a run.

### Geometry limits

- `validate` gives a warning, not an error, when a fleet's length plus gap exceeds the distance from a service point that
  fleet uses to its backbone junction: the first position of a row, a line (`d_1 / 2`) or a dock (`d_3 / 2`). The
  vehicle then holds the junction during its service. Equal lengths give no warning.
- The 1 m last legs (backbone bases, parking and station paths) are shorter than the reference vehicle. This stays a
  documented limit with no warning. The verification below must show that the reference plants do not stand still on it.
- A vehicle that stops on a node of capacity above 1 releases everything behind it, so its body no longer holds floor
  there. This rule of the traffic model is kept and documented for the plant.

### Verification

- All five plants run to their configured horizons under `WaitOnly` with the reference set, the load plant for its whole
  37 days. Acceptance: no failure, no stuck wait, no standstill.
- The lane, aisle and conservation invariants of the plant's tests run with bodies and the passing speed on.
- With length, gap and passing speed set back to 0, 0 and `None`, the reference plants give the results published today.
- The deadlock survey is run again under `WaitOnly` with the new values. The advice on choosing a traffic policy is
  corrected where the survey contradicts it.
- The table of hashes of the reference configurations in the plant's tests changes for all five.
- If a reference plant fails its acceptance, the work stops and the result goes to Davide. The vehicle or the plant is
  not adjusted to make it pass.

Evidence so far: the small, transverse (an order every 300 s) and load (5 days) plants ran at 1.2, 2 and 3 m under
both traffic policies, without a passing speed. All reached the horizon with no deadlock and every due order completed.
Traffic waits under `WaitOnly` at 0 and 2 m: 0 and 0, 51 and 68, 915 and 1459.

A throwaway prototype of the passing rule then ran all five plants with the values above, under `WaitOnly`, to their
horizons: the load plant for 37 days on three seeds. Every run completed with no failure, stuck wait or standstill, and
the load plant completed every due order. The small plant's events kept their times. The prototype ran without the
invariants and without the deadlock survey, so the verification above is still to be done on the real
implementation.

## Part 3: the map

At true size, a vehicle on a two-lane strip is drawn in the middle of the right-hand lane, seen in its direction of
travel: half a lane to the right of the line of nodes.

    now:    --[C-1><C-2]--        new:   ------<C-2]--
                                         --[C-1>------

- **Moving on a passing arc:** shifted, for the whole arc, whether or not it meets anyone.
- **Standing on a node:** shifted when a passing strip at that node runs along its heading. A vehicle that travels along
  a backbone and stops therefore does not move sideways.
- **Entering, leaving or turning:** the shift changes at the node, at once, as the heading does today. No easing.
- **Two vehicles at rest that would be drawn at the same point** of a node on a passing strip: they are drawn one lane
  apart across their heading, in natural id order. Vehicles with different headings on one node can still overlap
  in part; the page on reading the map says so.
- Everything attached to the vehicle follows the drawn position: label, ring, wait line, the selected
  vehicle's route ahead and the clickable area.
- The model's position `x`, `y` is unchanged. At symbol level nothing changes.
- It is derived from the recorded layout, so existing recordings show it too.

A vehicle with no length is still drawn 1 m by 1 m, as documented. The reference plants no longer have such vehicles.

## What else moves

- The table of results and the text on the reference plants page, and the values of tests that depend on traffic.
- Pages that say passing is free or that plant runs with a length are not verified: known limits, fixed rules, traffic
  explanation, configuration, geometry, the traffic reference, reading the map. The two installed skills where they
  describe these.
- The map's fixture frames, browser baselines (made on Linux Chromium) and packaged Studio assets.
- `CHANGELOG.md`: the reference plants' results change, with the overrides that restore the earlier ones. The INCOM 2027
  paper is tied to 0.19.0 and stays reproducible from that tag.

## Constraints

- A kept route search must still answer exactly as a fresh one; passing does not enter a route's cost.
- Observers never change results.
- Development files, this one included, are removed before the merge, and nothing that stays refers to them.

## Left to the builder

- How the decision travels from the grant to the trip, and how the per-arc cap enters the cached caps of a run. For a
  profile without limits the arc's plan is computed today before the claim, so it must be computed again after a grant
  that carries a cap.
- Names of internal members, the split into commits, and which tests carry each check.
- One branch and one pull request close both issues. The map part can be built independently of the other two.

## Calls to check

1. `validate` only warns about a vehicle so long that it blocks a junction while it works at a row, a line or a dock.
2. The shift on the map changes at once at a node, with no easing.
3. Two stopped vehicles that coincide are drawn one lane apart.
4. If a reference plant fails with bodies, the work stops for a decision.
5. Both issues go in one pull request.
