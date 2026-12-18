# Traffic

This page lists the traffic controllers, the traffic policies and the values a controller exchanges with a
travelling vehicle. Use it to look up the arguments of `ReservationController` or the reactions a policy can
answer.

A traffic controller grants each vehicle the nodes and segments it needs to move. `FreeFlowController`, the
default, grants everything; `ReservationController` enforces occupancy.
[The traffic model](../../intralogistics/explanation/traffic.md) explains it, and the
[traffic reference](../../intralogistics/reference/traffic.md) states the rules.

## Controllers

::: simulatte.intralogistics.TrafficController

::: simulatte.intralogistics.FreeFlowController

::: simulatte.intralogistics.ReservationController

::: simulatte.intralogistics.Zone

::: simulatte.intralogistics.TrafficView


## Policies and reactions

A policy decides how a waiting vehicle reacts: keep waiting, take another route, step aside or give up.

::: simulatte.intralogistics.TrafficPolicy

::: simulatte.intralogistics.StandardTrafficPolicy

::: simulatte.intralogistics.WaitOnly

::: simulatte.intralogistics.KeepWaiting

::: simulatte.intralogistics.Reroute

::: simulatte.intralogistics.StepAside

::: simulatte.intralogistics.GiveUp

::: simulatte.intralogistics.StayIdle


## Values for a controller of your own

What a controller and a policy exchange with a travel. You need these only to write a controller or a policy;
a model that configures the built-in ones does not.

A controller of your own that emits `traffic.wait_started`, `traffic.wait_stuck` or `traffic.deadlock` also
keeps the fleets' traffic counters, with `count_traffic` and `counter_deltas`.

::: simulatte.intralogistics.Claim

::: simulatte.intralogistics.ClaimItem

::: simulatte.intralogistics.ClaimRequest

::: simulatte.intralogistics.Segment

::: simulatte.intralogistics.Corridor

::: simulatte.intralogistics.WaitHooks

::: simulatte.intralogistics.TrafficWait

::: simulatte.intralogistics.Blocker

::: simulatte.intralogistics.Disposition
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.Granted

::: simulatte.intralogistics.Passing

::: simulatte.intralogistics.Rerouted

::: simulatte.intralogistics.SteppedAside

::: simulatte.intralogistics.GaveUp

::: simulatte.intralogistics.traffic.count_traffic

::: simulatte.intralogistics.traffic.counter_deltas
