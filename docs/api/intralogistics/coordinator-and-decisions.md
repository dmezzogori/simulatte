# Coordinator and decisions

This page lists the coordinator, the controller, the decisions a slot can answer, the view a slot reads and
the stock slots. Use it to look up a decision's fields, a slot's parameters or a method of `Coordinator`.

[The decision round](../../intralogistics/explanation/decision-round.md) explains when slots are asked. The
reference pages state the rules: [the view's queries](../../intralogistics/reference/view.md) and
[triggers, decisions and rule names](../../intralogistics/reference/decisions-and-rules.md).

## Coordinator and controller

One `Coordinator` per environment owns the fleets and the open transport requests and runs the decision
round. A `Controller` bundles the slots it asks: charging, dispatch and rest.

::: simulatte.intralogistics.Coordinator

::: simulatte.intralogistics.TransportRequest

::: simulatte.intralogistics.Controller


## Triggers and decisions

A slot answers one decision, a `Wait` or `None`. A decision that breaks a rule fails the run with
`RunFailure("invalid_decision")`.

::: simulatte.intralogistics.Trigger
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.Decision

::: simulatte.intralogistics.Assign

::: simulatte.intralogistics.Revoke

::: simulatte.intralogistics.ReplacePallet

::: simulatte.intralogistics.Send

::: simulatte.intralogistics.Charge

::: simulatte.intralogistics.Stay

::: simulatte.intralogistics.Wait

::: simulatte.intralogistics.InvalidDecision

::: simulatte.intralogistics.register_rules

::: simulatte.intralogistics.control.RULES


## Slot protocols

A slot has `listens`, the triggers it is asked at, and `decide(view)`.

::: simulatte.intralogistics.Dispatch

::: simulatte.intralogistics.Rest

::: simulatte.intralogistics.Charging


## The view

The read-only view a slot decides from.

::: simulatte.intralogistics.View


## Stock slots

::: simulatte.intralogistics.NearestIdle

::: simulatte.intralogistics.RoundRobin

::: simulatte.intralogistics.StayInPlace

::: simulatte.intralogistics.NearestParking

::: simulatte.intralogistics.ThresholdThenFull

::: simulatte.intralogistics.EnergyAware


## Builders

::: simulatte.intralogistics.build_simple_system

::: simulatte.intralogistics.SimpleSystem
