# Plant controller, slots and view

This page lists the plant's controller, the protocols of its decision slots, the decisions a slot returns, the
view that every slot reads and the triggers. Use it to look up a query of `PlantView` or the fields of a decision.

Every name on this page is imported from `simulatte.intralogistics.plant`. The plant asks its slots in a fixed
order, and each slot reads a `PlantView`. [Write a decision slot](../../plant/how-to/write-a-decision-slot.md)
shows the steps. The reference pages state the rules: [slots and triggers](../../plant/reference/slots.md) and
[the plant view](../../plant/reference/view.md).

## Controller

::: simulatte.intralogistics.plant.PlantController

## The view

::: simulatte.intralogistics.plant.PlantView

::: simulatte.intralogistics.plant.forbidden_reads

## Slots and decisions

::: simulatte.intralogistics.plant.AreaAssignment

::: simulatte.intralogistics.plant.Storage

::: simulatte.intralogistics.plant.Retrieval

::: simulatte.intralogistics.plant.MissionsAB

::: simulatte.intralogistics.plant.MissionsC

::: simulatte.intralogistics.plant.AssignArea

::: simulatte.intralogistics.plant.PlantDecision

::: simulatte.intralogistics.plant.CommitmentState

::: simulatte.intralogistics.plant.MissionType

::: simulatte.intralogistics.plant.mission_type

## Triggers and rule names

::: simulatte.intralogistics.plant.PlantTrigger
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.plant.PERMITTED

::: simulatte.intralogistics.plant.PLANT_RULES

::: simulatte.intralogistics.plant.AREA_ASSIGNMENT_TRIGGERS

::: simulatte.intralogistics.plant.MISSIONS_AB_TRIGGERS

::: simulatte.intralogistics.plant.MISSIONS_C_TRIGGERS

::: simulatte.intralogistics.plant.REST_TRIGGERS

::: simulatte.intralogistics.plant.CHARGING_TRIGGERS

::: simulatte.intralogistics.plant.BARRIER_SLOTS

::: simulatte.intralogistics.plant.COMMITMENT_STATES
