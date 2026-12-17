# Routing

This page lists the graph a network is written with and the routers. Use it to look up a router's parameters
or the fields of a `RouteRequest`.

A router finds the routes of a fleet's travels, and its cost ranks the candidates of a slot's decision. A cost
is in the router's own unit, so compare costs of one router only. The
[routers reference](../../intralogistics/reference/routing.md) states what each router minimises.

## Graph

`Node`, `Arc` and `LayoutGraph` are how a network is written by hand. Declare it with
`env.layout.set_network(Explicit(graph))`; components take [handles of the layout](../layout.md#handles), not
these objects.

::: simulatte.intralogistics.Node

::: simulatte.intralogistics.Arc

::: simulatte.intralogistics.LayoutGraph


## Routers

::: simulatte.intralogistics.Router

::: simulatte.intralogistics.RouteRequest

::: simulatte.intralogistics.Route

::: simulatte.intralogistics.ShortestDistanceRouter

::: simulatte.intralogistics.FastestRouter

::: simulatte.intralogistics.CongestionAwareRouter
