# Release policies

This page lists the policies that release jobs from the pre-shop pool to the shop floor, and the triggers that
call them. Use it to look up a policy's parameters.

[Production control](../guides/production-planning.md) describes what each policy does, and the
[release control tutorial](../tutorials/release-control-and-dispatching.md) builds a system with one.

## Policies

::: simulatte.policies.LumsCor

::: simulatte.policies.Slar

::: simulatte.policies.SlarLimit

::: simulatte.policies.Draco

::: simulatte.policies.ConWIP

::: simulatte.policies.ContinuousRelease


## Triggers

A trigger calls a policy's release function when a job arrives, when an operation completes or at fixed
intervals.

::: simulatte.policies.on_arrival_trigger

::: simulatte.policies.on_completion_trigger

::: simulatte.policies.periodic_trigger

::: simulatte.policies.starvation_avoidance
    options:
      show_root_heading: false
