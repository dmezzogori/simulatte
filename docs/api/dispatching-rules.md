# Dispatching rules

This page lists the rules that order the queue of a server. Use it to look up a rule's formula and parameters.

A rule is a function of a job and a server that returns a priority; the lowest value is served first. Pass it
to a builder as `priority_policies`. The [dispatching galleries](../examples/index.md) compare the rules on the
same shop.

## Stateless rules

Rules that read the job and the server only.

::: simulatte.dispatching_rules.shortest_processing_time

::: simulatte.dispatching_rules.earliest_due_date

::: simulatte.dispatching_rules.operational_due_date

::: simulatte.dispatching_rules.modified_operational_due_date

::: simulatte.dispatching_rules.critical_ratio

::: simulatte.dispatching_rules.first_come_first_served

::: simulatte.dispatching_rules.work_in_next_queue


## Parameterized rules

Factories that take parameters and return a rule.

::: simulatte.dispatching_rules.planned_slack_time

::: simulatte.dispatching_rules.slack_per_remaining_operation

::: simulatte.dispatching_rules.apparent_tardiness_cost

::: simulatte.dispatching_rules.cost_over_time

::: simulatte.dispatching_rules.raghu_rajendran


## System-state rules

FOCUS reads the state of the whole shop, so it is attached to the shop floor as a dispatcher.

::: simulatte.dispatching_rules.Focus

::: simulatte.dispatching_rules.FocusContext

::: simulatte.dispatching_rules.FocusPriorityRule
