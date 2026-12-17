# Fleet and missions

This page lists the vehicles, the fleet that owns them, the missions it carries out and the facilities a
vehicle uses. Use it to look up a constructor or a command of `Fleet`.

A fleet takes no decision: its commands are called by the slots of a controller.
[Pallets, holders and missions](../../intralogistics/explanation/pallets-holders-missions.md) explains the
model, and [Fleet commands and mission states](../../intralogistics/reference/fleet-and-missions.md) states
the rules each command checks.

## The fleet and its missions

::: simulatte.intralogistics.Fleet

::: simulatte.intralogistics.Mission

::: simulatte.intralogistics.MissionState
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.MissionExecutor

::: simulatte.intralogistics.MissionRules

::: simulatte.intralogistics.SendPurpose


## Vehicles

An `AGV` is one vehicle and an `AGVType` what its fleet's vehicles have in common. The state an AGV records
for a trace is listed in [Recorded state](../../intralogistics/reference/recorded-state.md).

::: simulatte.intralogistics.AGV

::: simulatte.intralogistics.AGVType

::: simulatte.intralogistics.AGVState
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.BUSY_STATES

::: simulatte.intralogistics.LiftSpeeds

::: simulatte.intralogistics.Battery


## Speed and kinematics

::: simulatte.intralogistics.SpeedProfile

::: simulatte.intralogistics.TrapezoidalProfile

::: simulatte.intralogistics.Kinematics


## Charging and parking

::: simulatte.intralogistics.ChargingStation

::: simulatte.intralogistics.StationUse

::: simulatte.intralogistics.ParkingArea
