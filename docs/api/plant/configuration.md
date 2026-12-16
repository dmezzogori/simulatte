# Plant configuration

This page lists the classes of a plant's configuration, the function that validates one and the functions that
return the reference plants. Use it to look up the type of a field or what `validate` returns.

Every name on this page is imported from `simulatte.intralogistics.plant`. The
[configuration reference](../../plant/reference/configuration.md) lists every field with its default and its
rule.

## Configuration

A `PlantConfig` is a frozen tree of the dataclasses below, read from and written to JSON.

::: simulatte.intralogistics.plant.PlantConfig

::: simulatte.intralogistics.plant.DemandConfig

::: simulatte.intralogistics.plant.ProductionConfig

::: simulatte.intralogistics.plant.DockConfig

::: simulatte.intralogistics.plant.WarehouseConfig

::: simulatte.intralogistics.plant.NetworkConfig

::: simulatte.intralogistics.plant.FleetsConfig

::: simulatte.intralogistics.plant.VehicleConfig

::: simulatte.intralogistics.plant.EnergyConfig

::: simulatte.intralogistics.plant.RunConfig

::: simulatte.intralogistics.plant.Dist

::: simulatte.intralogistics.plant.SkuRecord

::: simulatte.intralogistics.plant.CustomComposer

::: simulatte.intralogistics.plant.Profiles

::: simulatte.intralogistics.plant.ProfileSpec

::: simulatte.intralogistics.plant.CalibrationRecord

::: simulatte.intralogistics.plant.ConstructionRecord

## Validation

`validate` returns the problems of a configuration; the [failures reference](../../plant/reference/failures.md)
says how to read them.

::: simulatte.intralogistics.plant.validate

::: simulatte.intralogistics.plant.Problem

::: simulatte.intralogistics.plant.ConfigError

## Reference plants

Functions that return the reference plants as configurations. None of them names a policy. The
[reference plants](../../plant/reference/reference-plants.md) page describes each.

::: simulatte.intralogistics.plant.sr01_config

::: simulatte.intralogistics.plant.sr02_config

::: simulatte.intralogistics.plant.sr03a_config

::: simulatte.intralogistics.plant.sr03b_config

::: simulatte.intralogistics.plant.sr04_config

::: simulatte.intralogistics.plant.FixedComposer
