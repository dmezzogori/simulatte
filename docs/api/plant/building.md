# Building a plant

This page lists the builder of the plant, the checks it makes before a run, the `Plant` it returns and the
plant's coordinator, lines, batches and orders. Use it to look up an argument of `build_plant` or a member of
`Plant`.

Every name on this page is imported from `simulatte.intralogistics.plant`. The [tutorial](../../plant/tutorial.md)
builds a first plant, and the [failures reference](../../plant/reference/failures.md) says what `preflight` and
a run report.

## Builder and preflight

`build_plant` checks the configuration and the controller, declares the network and builds every component.

::: simulatte.intralogistics.plant.build_plant

::: simulatte.intralogistics.plant.plant_environment

::: simulatte.intralogistics.plant.preflight

::: simulatte.intralogistics.plant.Preflight

::: simulatte.intralogistics.plant.PreflightError

::: simulatte.intralogistics.plant.BatteryWarning

## The plant

::: simulatte.intralogistics.plant.Plant

::: simulatte.intralogistics.plant.PlantCoordinator

::: simulatte.intralogistics.plant.PlantRules

::: simulatte.intralogistics.plant.SLOT_NAMES

## Lines, batches and orders

::: simulatte.intralogistics.plant.ProductionLine
    options:
      inherited_members: [node]

::: simulatte.intralogistics.plant.Batch

::: simulatte.intralogistics.plant.ShippingOrder

::: simulatte.intralogistics.plant.LineState

::: simulatte.intralogistics.plant.BatchState
