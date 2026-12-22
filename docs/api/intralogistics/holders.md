# Holders

This page lists pallets, positions and the holders that own positions: buffers, stands, racks, staging areas,
docks and trucks. Use it to look up a holder's constructor and what its service costs.

[Pallets, holders and missions](../../intralogistics/explanation/pallets-holders-missions.md) explains the
model, and the [holders reference](../../intralogistics/reference/holders.md) states each holder's fields and
the rules its `check_reachable` answers.

## Pallets and positions

::: simulatte.intralogistics.SKU

::: simulatte.intralogistics.Pallet

::: simulatte.intralogistics.Position

::: simulatte.intralogistics.PositionState
    options:
      show_if_no_docstring: true

::: simulatte.intralogistics.create_pallet

::: simulatte.intralogistics.remove_pallet

::: simulatte.intralogistics.live_pallets


## The holder interface

What a holder defines and a fleet reads: the time and the phases of a service, whether a position can be
reached, and where a vehicle stands to serve it.

::: simulatte.intralogistics.Holder

::: simulatte.intralogistics.Service

::: simulatte.intralogistics.Phase

::: simulatte.intralogistics.Operation


## Buffer and stand

::: simulatte.intralogistics.Buffer
    options:
      inherited_members: [node]

::: simulatte.intralogistics.Stand
    options:
      inherited_members: [node]


## Rack

::: simulatte.intralogistics.Rack

::: simulatte.intralogistics.RackSlot

::: simulatte.intralogistics.RackSide


## Staging area

Each row of a staging area is a lane that one vehicle enters at a time.

::: simulatte.intralogistics.StagingArea

::: simulatte.intralogistics.Lane

::: simulatte.intralogistics.Side

::: simulatte.intralogistics.lanes.lane_route


## Dock and truck

::: simulatte.intralogistics.Dock
    options:
      inherited_members: [node]

::: simulatte.intralogistics.Truck
