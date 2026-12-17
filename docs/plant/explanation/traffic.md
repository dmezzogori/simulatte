# Traffic and deadlocks in the plant

A plant run can end in a deadlock: a few vehicles each wait for something that another of them holds, and none
can move. This page explains why that happens in the plant, shows the three shapes it takes, and helps you choose
the traffic policy that decides what happens next.

After it you can tell from a plant's fleets and layout which deadlocks to expect, and which traffic policy to
run. It assumes you have run a plant; the [overview](../index.md) does that. The rules it refers to are
stated in [fixed rules](../reference/fixed-rules.md#traffic), and the conditions and remedies, one by one, in
[known limits](../reference/known-limits.md).

## The floor in brief

The deadlocks of this page are named after places of the plant's network, which the
[overview](../index.md) does not name. This is the network of the small reference plant, `sr01_config()`:

![The network of the small reference plant with its parts named: a production line, interface A, two racks either side of a rack aisle, interface B with its backbone, two staging areas of three rows each, interface C and a dock; below each backbone its base, a parking area and a charging station](../../assets/plant/network-terms.svg)

<!-- Drawn by scripts/docs/plant_figures.py from plant_geometry and plant_network of sr01_config(). -->

*Blue nodes hold two vehicles, grey nodes one.*

- An **interface** is the strip of floor between two parts of the plant: interface A between the lines and the
  warehouse, B between the warehouse and the staging areas, C between the staging areas and the docks.
- A **backbone** is the vertical line of nodes in the middle of an interface. Everything on either side of the
  interface connects to it, so every vehicle that crosses the interface travels on it. At its foot, the **base**
  leads to the interface's parking area on one side and its charging station on the other.
- A **rack aisle** is the lane between two racks, from which a vehicle reaches their slots. A **staging row** is
  one of the three lanes of a staging area. The backbone node that a row joins is the row's **junction**.
- In a **longitudinal** warehouse, as in the figure, the rack aisles run in the direction of the flow, from
  interface A to interface B. In a **transverse** warehouse they run across it, between two **end aisles**, and
  **internal cross aisles** may cut them. The end aisles and the cross aisles are then the ways in and out.
- Fleets A and B are **separate** when each has its own vehicles: fleet A works on interface A and fleet B on
  interface B, and both enter the rack aisles. They are **shared** when `fleets.management_AB` makes them one
  fleet, whose vehicles serve both legs and travel on both interfaces.

[Geometry and node ids](../reference/geometry.md) draws both kinds of warehouse and names every node.

## How vehicles share the floor

Under congestion every node of the network holds a fixed number of vehicles, and a vehicle advances only when
the next piece of its route is free. Until then it waits where it is, and keeps what it holds. That last part is
what makes a deadlock possible: a waiting vehicle is itself an obstacle.

The plant's network is built to keep waiting vehicles out of each other's way in the two places where they
would most often collide.

**Rows and aisles admit one vehicle.** A staging row is a dead end: a vehicle enters it, serves a position and
leaves by the end it came in. A rack aisle is narrow, and every node of it is a place where a vehicle stops to
lift. Two vehicles inside either would face each other with no way round. So each row and each aisle is a zone
that one vehicle holds at a time, and a second vehicle is held back *outside* it, one node before the junction,
so that the way out stays free.

**Backbones have two lanes.** The three backbones carry the traffic of every fleet between the lines, the racks,
the staging areas and the docks. A vehicle held out of a row waits on a backbone node. With one lane, that
waiter, the vehicle leaving the row through the same node and a vehicle passing by would block one another at
once. So every backbone node holds two vehicles, and vehicles pass each other between backbone nodes. A pass
costs time when the plant has a passing speed, as the reference plants do; see
[fixed rules](../reference/fixed-rules.md#traffic).

**The reference policies do not queue vehicles.** Beyond what the network enforces, the reference mission
policies give a vehicle no mission into a row or an aisle that another vehicle is using, so they never send two
vehicles to one. A vehicle of theirs waits for a row only briefly, while the body of the vehicle leaving it clears
the zone, and few wait for an aisle. The node before a junction therefore stays free most of the time.

These three measures remove the common deadlocks. They do not make the network free of deadlock, because
capacity is finite everywhere: two lanes can fill, and a route can pass through a zone on its way somewhere else.
Three shapes remain.

## A backbone

![Two consecutive backbone nodes, each holding two vehicles. The upper pair waits for a place on the lower node and the lower pair for a place on the upper node](../../assets/plant/deadlock-backbone.svg)

<!-- Drawn by scripts/docs/plant_figures.py; a schematic, not a recorded frame. -->

*Four vehicles head-on across two backbone nodes. Each node is full, and each pair waits for a place on the other
node.*

A two-lane node holds two vehicles, and no more. When two vehicles going one way fill a node and two going the
other way fill the next, each pair waits for a place that the other pair holds. No row or aisle is involved:
vehicles on their way to park can form it by themselves.

A second form needs three vehicles: a vehicle waits for a row, and when the row is freed, the second place of the
junction it must step onto has been taken by a vehicle passing through.

Both need three or four vehicles on one backbone at once, so the shape depends on how many vehicles share a
backbone and how busy they are. Two vehicles in each fleet with separate fleets cannot form it. Four vehicles of
a shared fleet can. With four vehicles in each fleet at a high load, it becomes the normal end of a run under
`WaitOnly`.

The same shape forms between a backbone node and the end of a cross aisle of a transverse warehouse, where that
end is the gate between the warehouse and the staging areas.

## The swap of charging and parking

![The base of a backbone: a parking area reached by a branch on the left and a charging station reached by a branch on the right. A vehicle on the right branch asks for the whole left branch, and a vehicle on the left branch asks for the whole right branch](../../assets/plant/deadlock-swap.svg)

<!-- Drawn by scripts/docs/plant_figures.py; a schematic, not a recorded frame. -->

*Vehicle 1 has charged and leaves to park while vehicle 2 leaves the parking area to charge.*

Below each backbone, the parking area and the charging station are reached by two separate dead-end branches
that leave the base of the backbone on either side. A vehicle that enters a dead-end branch asks for the whole
branch at once, since it could not let anyone past inside it.

Take two vehicles of one fleet. One has finished charging and is sent to park; the other leaves the parking area
to charge. Each comes out of its branch onto the base and asks for the other's branch, whole. Each stands in the
branch that the other asks for. The two-lane node between them does not help, because neither asks for a place
on it alone.

Every plant has this geometry, so every plant with an active battery and at least two vehicles in a fleet can
meet it. The two moves must start within a few seconds of each other, so it is rare for any one charge and
becomes likely over a long run with small batteries, where vehicles charge often.

## An aisle crossing

![A production line node on the left, a backbone node, and a rack aisle on the right. A loaded vehicle on the line node waits for the aisle. A second vehicle inside the aisle waits for the line node](../../assets/plant/deadlock-aisle.svg)

<!-- Drawn by scripts/docs/plant_figures.py; a schematic, not a recorded frame. -->

*Vehicle 1 waits for the aisle that vehicle 2 holds, and vehicle 2 waits for the node that vehicle 1 stands on.*

The reference policies keep one active mission in an aisle. That rule looks at the aisle of the slot that a
mission serves. It does not look at the aisles that a *route* crosses.

In a longitudinal warehouse a rack aisle joins interface A to interface B, so it is also a way through. A vehicle
of a shared fleet that has dropped a pallet in staging and goes to park on the other side may be routed through
an aisle, and holds the aisle's zone while it crosses. Meanwhile a vehicle that has picked up a pallet on a line
waits, loaded, on the line's node for that aisle. If the crossing vehicle is then given the next pallet of the
same line, it waits at the aisle's entrance for the line's node. Each holds what the other needs.

A form with three vehicles is more frequent: two vehicles wait for an aisle on the two places of the backbone
node at its end, and the vehicle inside the aisle needs a place on that node to leave.

Routes cross aisles when fleets A and B are shared in a longitudinal warehouse, and when internal cross aisles
make an aisle a shortcut. With separate fleets in a longitudinal warehouse without cross aisles, fleet A works on
one side of the racks and fleet B on the other, and no route crosses. The form with three vehicles can still
occur there once a fleet has three or more vehicles.

## A deadlock is a result, not an error

A deadlock that the traffic policy does not resolve fails the run with a `RunFailure` of kind `deadlock`. The
[diagnosis](../reference/failures.md#deadlock) names the vehicles and what each holds and asks for, which is
enough to recognise the shapes above: look at the nodes.

The failure is a result about the plant and its policies under that traffic policy. A failed replication is
reported apart and never averaged with the others. What you should not do is treat the deadlock as noise and
rerun with another seed: the plant that deadlocked once will do so again at some rate.

Not every blocked plant fails. A vehicle can wait behind an idle one that nothing will move; no cycle exists, so
no deadlock is found, and the run ends at its horizon as a [standstill](../reference/kpis.md#standstill).

## Choosing a traffic policy

The plant has two traffic policies:

| | `WaitOnly` | `StandardTrafficPolicy` |
|---|---|---|
| A blocked vehicle | waits | waits; after a while it may take another route |
| An idle vehicle in the way | stays | is asked to make way |
| An unloaded vehicle that cannot get through | waits | may give up its travel and try again later |
| A deadlock | fails the run | is broken by moving one of its vehicles, when one can move |
| Results depend on a heuristic | no | yes |
| Cost | none | run time, where it has deadlocks to resolve |

Choose by what your plant has:

| Your plant | Use |
|---|---|
| a reference plant as given | `WaitOnly` |
| at most two vehicles in each fleet, separate fleets A and B, no battery | `WaitOnly` |
| more than two vehicles in a fleet | `StandardTrafficPolicy` |
| an active battery with two or more vehicles in a fleet | `StandardTrafficPolicy` |
| fleets A and B shared, or internal cross aisles | `StandardTrafficPolicy` |
| a comparison that must not depend on how deadlocks are broken | `WaitOnly`, on a plant small enough not to deadlock |

`WaitOnly` is the policy of the [reference set](../reference/policies.md#the-reference-set) for one reason: a
reference result should not depend on a heuristic that picks which vehicle gives way. On the reference plants
as given the two policies complete the same orders, so nothing is lost. On a plant that deadlocks, `WaitOnly`
tells you so plainly and `StandardTrafficPolicy` lets you measure it anyway.

Whichever you choose, use the same one for every policy you compare. Capacities and traffic rules are part of the
plant, and a comparison across traffic policies compares two plants.

`StandardTrafficPolicy` resolves the three shapes above, and is still not a guarantee:
[known limits](../reference/known-limits.md#deadlocks-under-waitonly) lists the cases it does not resolve.
[The traffic model](../../intralogistics/explanation/traffic.md) explains how both policies work in any
network.

## Designing a plant that deadlocks less

Some choices in the configuration make the shapes less likely under either policy:

- **Keep fleets A and B separate** in a longitudinal warehouse, so that no route crosses an aisle.
- **Give a dock two staging areas.** With one, the node where a vehicle waits for the middle row is the dock's own
  node, which holds one vehicle.
- **Keep `cross_aisle_capacity` at 2** in a transverse warehouse, so that vehicles held out of an aisle wait on a
  two-lane end aisle.
- **Size batteries generously.** Vehicles that charge rarely seldom meet at the base of a backbone.
- **In a policy of your own, never queue vehicles** for a row or an aisle:
  [known limits](../reference/known-limits.md#a-policy-that-sends-several-vehicles-to-one-row-or-aisle) says how.
