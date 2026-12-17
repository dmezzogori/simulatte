# The plant view

Every slot receives a `PlantView`: a read-only view of the live state of the plant. This page is the reference
for every query of the view, for the fields of the orders it returns, and for what a policy may and may not read.

You need it to write a policy of your own. [Slots and triggers](slots.md) says when a slot is asked and what it
may answer.

`PlantView` has every query of the `View` of the fleet layer, the generic intralogistics components that the
plant is built from, and adds the plant's. An alternative shown by the view is not a reservation: only an applied
decision reserves anything.

## Orders

| Query | Returns |
|---|---|
| `orders()` | the issued orders that are not completed, by sequence |
| `releasable()` | those of `orders()` whose release, `appointment − k`, is not later than now, by (appointment, sequence) |
| `eligible()` | the orders that may be assigned an area: issued, not completed, never assigned; by sequence |
| `yard()` | the orders whose truck has arrived and not entered its dock, by arrival, then sequence |
| `order_of(area)` | the order that `area` holds, or `None` for a free area |
| `commitment(pallet)` | the order that `pallet` is committed to, or `None` |
| `commitment_states(order, sku=None)` | the pallets committed to `order`, of `sku` or of every SKU, counted by state |

`commitment_states` has the five keys of `COMMITMENT_STATES`, in this order: `in_rack`, `to_staging`,
`in_staging`, `to_truck` and `delivered`. [Commitment states](fixed-rules.md#commitment-states) defines each.

### The fields of an order

Each order is a `ShippingOrder`:

| Field | Holds |
|---|---|
| `id`, `sequence` | `order-<n>` and `n`, from 1 |
| `issue`, `appointment`, `deadline`, `release` | its times, in seconds |
| `composition` | its `(SKU, quantity)` pairs, in the order its batches are produced |
| `quantity` | its total number of pallets |
| `requested(sku)`, `committed(sku)`, `residual(sku)` | pallets of `sku` it requests, that are committed to it, and the difference |
| `area`, `dock` | its staging area and dock; `None` before its assignment; kept once the area is freed |
| `assignment`, `assigned_at` | the number of its area assignment over the run, from 1, and its instant |
| `actual_arrival` | when its truck arrived in the yard; `None` until it has |
| `truck` | its truck at its dock, from its admission to its departure; `None` before and after |
| `entered_at` | when its truck entered its dock |
| `loading_end`, `completed` | when its truck left, and whether it has |
| `expected` | its expected positions in its area, in the order of the [column rules](fixed-rules.md#columns) |
| `open_column`, `pick_column` | the column open for drop-offs and the column for pick-ups, numbered from 1; `None` before the assignment, and `pick_column` once every pick-up has happened |
| `column(position)` | the column of a position of its area, from 1 |
| `dropped(position)`, `picked(position)`, `used(position)` | whether its drop-off there has happened, whether its pick-up has, and whether the position was used and emptied |

## Production and racks

| Query | Returns |
|---|---|
| `lines()` | the production lines, by index |
| `batches()` | every batch of the released orders, completed ones included, each with its `state` (`pending`, `assigned`, `completed`), its `line` and its counts `produced` and `picked` |
| `ready_pallets()` | the pallets that wait on a line's stand for their pick-up, by their order's appointment, then the instant each was ready, then the line |
| `ready_at(pallet)` | the instant a line put `pallet` on its stand |
| `racks()` | the racks, by aisle |
| `free_slots()` | the rack slots that are free and not reserved, by rack, then index |
| `level_height(slot)` | the height of a rack slot's level, in metres |
| `stock(sku)` | the pallets of `sku` available in the racks: in a slot, with no exit reservation, committed to no order |
| `entered_at(pallet)` | when `pallet` entered the warehouse, the end of its drop-off into a slot; `None` before |
| `ordinal(pallet)` | the creation order of `pallet` over the run, from 1 |
| `aisle_of(slot)` | the id of the aisle zone that serves a rack slot, `aisle:W<k>` |
| `vehicle_aisle(agv)` | the aisle a vehicle is in, or `None` |
| `held_aisles(agv)` | the aisles held for `agv`, see [held rows and aisles](#held-rows-and-aisles) |

A pallet in `ready_pallets()` whose A mission is already confirmed stays in the list until its pick-up.

## Staging areas and docks

| Query | Returns |
|---|---|
| `areas()` | the staging areas, by (dock, area) |
| `free_areas()` | the areas that hold no order, by (dock, area) |
| `drop_position(order)` | the position at which the next B mission of `order` may drop off; `None` before the assignment and while every position of the open column is reserved or done |
| `pick_pallets(order)` | the pallets that a C mission of `order` may pick now, by decreasing row; a pallet of the column still to arrive is not listed |
| `row_of(position)` | the id of the lane zone of a staging position's row, `lane:SA<g>.<a>:<r>` |
| `vehicle_row(agv)` | the row a vehicle is in, or `None` |
| `held_rows(agv)` | the rows held for `agv`, see [held rows and aisles](#held-rows-and-aisles) |
| `docks()` | the docks, by index; `dock.truck` is the truck at each, or `None` |
| `dock_of(area)` | the dock that `area` belongs to |
| `dock_queue(dock)` | the orders of the dock's queue whose truck has not entered, in the order of their assignment; admission considers only the first |
| `truck_position(order)` | the first free, unreserved position of the order's truck; `None` when the truck is not at its dock or is full |

### Held rows and aisles

`held_rows(agv)` and `held_aisles(agv)` serve a rule that the reference mission policies keep and that the plant
does not enforce: at most one active mission in a staging row and in a rack aisle.

| | Held for `agv` while |
|---|---|
| A row | another vehicle is in it, or another vehicle's mission, confirmed and not concluded, has its staging-side position there: the destination of a B mission, the origin of a C mission |
| An aisle | another vehicle is in it, or another vehicle's confirmed mission still has its rack service to do there: an A mission until it concludes, a B mission until its pallet is picked up |

Both leave out `agv` itself. A vehicle counts in the row or aisle of the node its motion goes to, so a vehicle
that leaves one is out of it from its departure, when `ROW_LEFT` or `AISLE_LEFT` is raised. A policy that gives
`agv` no mission into a held row or aisle never sends two vehicles to one;
[known limits](known-limits.md#a-policy-that-sends-several-vehicles-to-one-row-or-aisle) says what happens
otherwise. A vehicle with a length holds the row's or the aisle's zone until its body has left, a few seconds after
its departure, so a vehicle sent there at once can wait briefly outside.

## Fleets and routes

| Query | Returns |
|---|---|
| `fleet_of(role)` | the fleet that serves `"A"`, `"B"` or `"C"`; `fleet-AB` for A and B under shared management |
| `free_vehicles(fleet)` | the vehicles of `fleet` with no mission in progress or queued, not sent to charge, and idle or on a rest or make-way move; in index order |
| `dedication(agv)` | the truck that a C vehicle is dedicated to, or `None`; always `None` under shared management of C |
| `dedicated_to(truck)` | the C vehicle dedicated to `truck`, or `None` |
| `start_node(agv, *, pick_up=None)` | where the next travel of `agv` starts; with `pick_up`, a position, where a mission that picks up there would start |
| `distance(origin, destination, *, loaded=False)` | the length in metres of the shortest route over the network, ignoring vehicles and batteries; `inf` without a route |
| `route_length(agv, origin, destination, *, loaded=False)` | the length of the route that the fleet's router gives `agv`; `inf` without a route |
| `route_cost(agv, origin, destination, *, load_weight=0.0, purpose="travel", loaded=False)` | the router's cost of that route, comparable only within one router |
| `storage(pallet)` | the rack slots that the storage slot proposes for `pallet`, best first; empty without a storage slot |
| `retrieval(order, sku)` | the pallets that the retrieval slot proposes, best first; empty without a retrieval slot |

In `distance`, `route_length` and `route_cost` a position stands for its node. `loaded` says whether the vehicle
carries a pallet on that leg: it leaves an origin position after a pick-up and reaches a destination position to
drop off.

!!! warning "A route query about a vehicle with an empty battery fails the run"
    `route_length` and `route_cost` fail the run with `battery_depleted` when the vehicle's battery is empty,
    unless the vehicle stands on a charging station of its fleet. `distance` takes no vehicle and never does.

`start_node` matters for a vehicle on a rest or make-way move, which is free and can be given a mission: its
next travel starts where the move would come to rest if it were interrupted now, not at its last node.

## The configuration

| Query | Returns |
|---|---|
| `config` | the plant's [configuration](configuration.md), with its defaults filled |
| `k` | the production lead `k`, in seconds |

## Queries of the fleet layer

These come from the generic `View` and are the ones a plant policy most often needs:

| Query | Returns |
|---|---|
| `now` | the present time |
| `fleets()` | the plant's fleets |
| `idle_vehicles(fleet=None)` | the idle vehicles, of one fleet or of all; a vehicle that has charged and still stands on its station is not among them |
| `node(agv)` | the node a vehicle is on |
| `charging(agv)` | whether a vehicle is sent to charge: true from the charge decision until the vehicle leaves the station |
| `level(agv)` | a vehicle's battery level; `None` for a vehicle without a battery |
| `stations(fleet)`, `parking(fleet)` | the charging stations and the parking areas of a fleet |
| `parking_free(area)` | the places of a parking area that are neither taken nor reserved |
| `on_service_node(agv)` | whether a vehicle stands on a service node; always false under free flow |
| `pallets(sku=None, *, holder=None, available=False)` | the live pallets, filtered |

[The view's queries](../../intralogistics/reference/view.md) lists every query of the generic view.

## What a slot may know of the demand

A slot sees what a real control system could know:

- an order from its issue time: its composition, appointment and deadline;
- a truck's actual arrival only when the truck arrives;
- the laws of the demand, in `view.config`: the interarrival law, the lead-time law and the law of the trucks'
  deviation. Knowing how punctual trucks are is what a planner knows.

It never sees a future order, the deviation of a truck that has not arrived, the demand trace, or a random
stream of the demand. With a constant deviation the arrivals are deterministic, and a policy can infer them from
the law.

## What a policy may read

A policy may read the queries listed on this page and the documented fields of what they return: an order's
fields as listed above and, for any other object, the fields that the
[API reference](../../api/intralogistics.md) documents for its class. Anything else is outside the benchmark, and
a comparison that uses it is not a comparison of policies on the plant. In particular a policy may not:

- read an attribute of a returned object that is not one of its documented fields;
- reach the environment. Every component holds it as `.env`, so `view.areas()[0].env` reaches it, and through it
  the coordinator, the demand trace and every random stream;
- call a method that changes the state outside an answer, a fleet's commands among them (`assign`, `revoke`,
  `replace_pallet`, `send`, `charge`);
- rebuild a random stream of the run from the seed that the configuration shows, `view.config.run.seed`. That is
  reading a draw before its event;
- read the `Plant` that `build_plant` returned, its `coordinator` or its `demand_trace`.

Python cannot make the view a sandbox, so this is a rule you keep, not a barrier. A policy that needs random
numbers defines `attach(rng)` and draws from the stream it is given.

### Checking a policy module

`forbidden_reads(source)` checks the text of a policy module for the direct forms of these reads. It returns one
line for each read it finds, as `"line <n>: <what>"`, and an empty list for a module that has none:

```python { .run }
from simulatte.intralogistics.plant import forbidden_reads

source = """
class PeekAtTheClock:
    def choose(self, view, order, sku):
        return sorted(view.stock(sku), key=lambda pallet: pallet.holder.env.now)
"""
print(forbidden_reads(source))
```

```text
['line 4: attribute env']
```

Run it on your own module before you publish a comparison:
`forbidden_reads(Path("my_policies.py").read_text())`.

| It reports | |
|---|---|
| an attribute `env` or `coordinator` | on any object |
| an attribute whose name starts with `_` | except on `self`, `super()` and `type(self)` |
| a `getattr` of such a name, or of a computed name | |
| `vars`, `attrgetter`, `eval` and the other names that read attributes by a computed name | |

It parses the text and runs nothing; text that does not parse raises `SyntaxError`. It sees direct forms only:
not what a helper in another module reads, nor an environment that the policy was given and keeps under another
name. An empty list is therefore not a proof. The reference policies pass it.
