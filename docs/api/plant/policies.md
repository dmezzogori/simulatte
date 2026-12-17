# Plant reference policies

This page lists the named policies of the plant's slots and the functions that choose one by name. Use it to
look up a policy's parameters.

Every name on this page is imported from `simulatte.intralogistics.plant`. Choose a policy by name with `policy`
or `plant_controller`, or write your own. The [reference policies](../../plant/reference/policies.md) page says
what each policy decides.

The named policies of the `rest`, `charging`, `traffic` and `routing` slots are those of the fleet layer. Their
entries are on [Coordinator and decisions](../intralogistics/coordinator-and-decisions.md),
[Traffic](../intralogistics/traffic.md) and [Routing](../intralogistics/routing.md).

## Choosing by name

::: simulatte.intralogistics.plant.REFERENCE_POLICIES

::: simulatte.intralogistics.plant.policy

::: simulatte.intralogistics.plant.plant_controller

## Area assignment

::: simulatte.intralogistics.plant.AssignAtRelease

::: simulatte.intralogistics.plant.AssignAtRetrievalStart

## Storage

::: simulatte.intralogistics.plant.RandomFreeSlot

::: simulatte.intralogistics.plant.RandomNearestSlot

## Retrieval

::: simulatte.intralogistics.plant.RandomPallet

::: simulatte.intralogistics.plant.FifoPallet

::: simulatte.intralogistics.plant.NearestPallet

::: simulatte.intralogistics.plant.FarthestPallet

## Missions

::: simulatte.intralogistics.plant.OldestRequestNearestVehicle

::: simulatte.intralogistics.plant.ByAssignmentNearestVehicle
