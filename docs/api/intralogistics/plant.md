# Plant warehouse

This page lists the API of the plant warehouse: the configuration, the sizer, the builder, the decision
slots, the reference policies, the demand and the KPIs. Use it to look up a field of the configuration, a
query of `PlantView` or the parameters of a policy.

Every name is imported from `simulatte.intralogistics.plant`, which `import simulatte` does not load. To learn
the model, start from the [plant overview](../../guides/plant.md).

## Configuration

A `PlantConfig` is a frozen tree of the dataclasses below, read from and written to JSON. The
[configuration reference](../../plant/reference/configuration.md) lists every field with its default.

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


## Sizing

`size` computes the counts a configuration leaves out. The [sizing reference](../../plant/reference/sizing.md)
gives the formulas.

::: simulatte.intralogistics.plant.size

::: simulatte.intralogistics.plant.DemandSummary

::: simulatte.intralogistics.plant.Targets

::: simulatte.intralogistics.plant.SizingReport

::: simulatte.intralogistics.plant.Candidate

::: simulatte.intralogistics.plant.Iteration


## Geometry and network

The [geometry reference](../../plant/reference/geometry.md) describes the plant's shape and node ids.

::: simulatte.intralogistics.plant.plant_geometry

::: simulatte.intralogistics.plant.PlantGeometry

::: simulatte.intralogistics.plant.AreaGeometry

::: simulatte.intralogistics.plant.AisleGeometry

::: simulatte.intralogistics.plant.Box

::: simulatte.intralogistics.plant.plant_network

::: simulatte.intralogistics.plant.PlantNetwork

::: simulatte.intralogistics.plant.NodeRole


## Building a plant

`build_plant` checks the configuration and the controller, declares the network and builds every component.

::: simulatte.intralogistics.plant.build_plant

::: simulatte.intralogistics.plant.plant_environment

::: simulatte.intralogistics.plant.preflight

::: simulatte.intralogistics.plant.Preflight

::: simulatte.intralogistics.plant.PreflightError

::: simulatte.intralogistics.plant.BatteryWarning

::: simulatte.intralogistics.plant.Plant

::: simulatte.intralogistics.plant.PlantCoordinator

::: simulatte.intralogistics.plant.PlantRules

::: simulatte.intralogistics.plant.ProductionLine

::: simulatte.intralogistics.plant.Batch

::: simulatte.intralogistics.plant.ShippingOrder

::: simulatte.intralogistics.plant.SLOT_NAMES

::: simulatte.intralogistics.plant.LineState

::: simulatte.intralogistics.plant.BatchState


## Controller, slots and the view

The plant asks its slots in a fixed order and each slot reads a `PlantView`. The reference pages state the
rules: [slots and triggers](../../plant/reference/slots.md) and [the plant view](../../plant/reference/view.md).

::: simulatte.intralogistics.plant.PlantController

::: simulatte.intralogistics.plant.PlantView

::: simulatte.intralogistics.plant.forbidden_reads

::: simulatte.intralogistics.plant.AreaAssignment

::: simulatte.intralogistics.plant.Storage

::: simulatte.intralogistics.plant.Retrieval

::: simulatte.intralogistics.plant.MissionsAB

::: simulatte.intralogistics.plant.MissionsC

::: simulatte.intralogistics.plant.AssignArea

::: simulatte.intralogistics.plant.PlantDecision

::: simulatte.intralogistics.plant.PlantTrigger
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.plant.CommitmentState

::: simulatte.intralogistics.plant.MissionType

::: simulatte.intralogistics.plant.mission_type

::: simulatte.intralogistics.plant.PERMITTED

::: simulatte.intralogistics.plant.PLANT_RULES

::: simulatte.intralogistics.plant.AREA_ASSIGNMENT_TRIGGERS

::: simulatte.intralogistics.plant.MISSIONS_AB_TRIGGERS

::: simulatte.intralogistics.plant.MISSIONS_C_TRIGGERS

::: simulatte.intralogistics.plant.REST_TRIGGERS

::: simulatte.intralogistics.plant.CHARGING_TRIGGERS

::: simulatte.intralogistics.plant.BARRIER_SLOTS

::: simulatte.intralogistics.plant.COMMITMENT_STATES


## Reference policies

The named policies of each slot. Choose one by name with `policy` or `plant_controller`, or write your own.
The [reference policies](../../plant/reference/policies.md) page says what each does.

::: simulatte.intralogistics.plant.REFERENCE_POLICIES

::: simulatte.intralogistics.plant.policy

::: simulatte.intralogistics.plant.plant_controller

::: simulatte.intralogistics.plant.AssignAtRelease

::: simulatte.intralogistics.plant.AssignAtRetrievalStart

::: simulatte.intralogistics.plant.RandomFreeSlot

::: simulatte.intralogistics.plant.RandomNearestSlot

::: simulatte.intralogistics.plant.RandomPallet

::: simulatte.intralogistics.plant.FifoPallet

::: simulatte.intralogistics.plant.NearestPallet

::: simulatte.intralogistics.plant.FarthestPallet

::: simulatte.intralogistics.plant.OldestRequestNearestVehicle

::: simulatte.intralogistics.plant.ByAssignmentNearestVehicle


## Demand

A plant takes its orders from the built-in generator, from a generator of your own or from a recorded demand
trace. The [demand reference](../../plant/reference/demand.md) states the rules.

::: simulatte.intralogistics.plant.Order

::: simulatte.intralogistics.plant.DemandContext

::: simulatte.intralogistics.plant.DemandGenerator

::: simulatte.intralogistics.plant.DemandFactory

::: simulatte.intralogistics.plant.DemandError

::: simulatte.intralogistics.plant.check_order

::: simulatte.intralogistics.plant.DemandTrace

::: simulatte.intralogistics.plant.TRACE_FILE

::: simulatte.intralogistics.plant.TRACE_SCHEMA

::: simulatte.intralogistics.plant.TRACE_VERSION

::: simulatte.intralogistics.plant.builtin_demand

::: simulatte.intralogistics.plant.BuiltinDemand

::: simulatte.intralogistics.plant.BuiltinGenerator

::: simulatte.intralogistics.plant.Composer

::: simulatte.intralogistics.plant.prepare_demand

::: simulatte.intralogistics.plant.PreparedDemand

::: simulatte.intralogistics.plant.DemandReport

::: simulatte.intralogistics.plant.ShareDeviation

::: simulatte.intralogistics.plant.demand_shares


## Profiles and calibration

The profiles the built-in generator composes orders from, and the steps that construct and calibrate them.

::: simulatte.intralogistics.plant.Profile

::: simulatte.intralogistics.plant.ProfileComposer

::: simulatte.intralogistics.plant.Summary

::: simulatte.intralogistics.plant.SkuSummary

::: simulatte.intralogistics.plant.expected_summary

::: simulatte.intralogistics.plant.observed_summary

::: simulatte.intralogistics.plant.exact_shares

::: simulatte.intralogistics.plant.bases

::: simulatte.intralogistics.plant.calibrate

::: simulatte.intralogistics.plant.calibrated_specs

::: simulatte.intralogistics.plant.fingerprint

::: simulatte.intralogistics.plant.mono_probability

::: simulatte.intralogistics.plant.construct_profiles

::: simulatte.intralogistics.plant.Construction

::: simulatte.intralogistics.plant.class_counts

::: simulatte.intralogistics.plant.target_shares

::: simulatte.intralogistics.plant.sampler

::: simulatte.intralogistics.plant.index


## KPIs

`Plant.attach_kpis()` attaches the collectors. The [KPIs reference](../../plant/reference/kpis.md) defines each KPI.

::: simulatte.intralogistics.plant.PlantKPIs

::: simulatte.intralogistics.plant.PlantCollectors


## Events

The events the plant adds. The [event catalogue](../../reference/events.md) lists their fields.

::: simulatte.intralogistics.plant.OrderIssued

::: simulatte.intralogistics.plant.OrderReleased

::: simulatte.intralogistics.plant.OrderAssigned

::: simulatte.intralogistics.plant.OrderStaged

::: simulatte.intralogistics.plant.OrderLoaded

::: simulatte.intralogistics.plant.OrderCompleted

::: simulatte.intralogistics.plant.BatchAssigned

::: simulatte.intralogistics.plant.ProductionStarted

::: simulatte.intralogistics.plant.ProductionFinished

::: simulatte.intralogistics.plant.BatchCompleted

::: simulatte.intralogistics.plant.ColumnOpened

::: simulatte.intralogistics.plant.ColumnDone

::: simulatte.intralogistics.plant.AreaFreed

::: simulatte.intralogistics.plant.CommitmentMade

::: simulatte.intralogistics.plant.CommitmentReleased

::: simulatte.intralogistics.plant.TruckYardArrived

::: simulatte.intralogistics.plant.TruckAdmitted

::: simulatte.intralogistics.plant.DedicationStarted

::: simulatte.intralogistics.plant.DedicationEnded
