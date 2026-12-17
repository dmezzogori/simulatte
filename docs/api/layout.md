# Layout

This page lists the layout API: the layout of an environment, the declarations of a transport network, the
handles that components take and the errors. Use it to look up a declaration's fields or a method of `Layout`.

Every environment has one layout, `env.layout`. It positions the entities and holds the transport network.
[Layouts and networks](../intralogistics/explanation/layouts.md) explains the model,
[Declare a network and place facilities](../intralogistics/how-to/declare-a-network.md) shows the steps, and the
[placement rules](../intralogistics/reference/placement.md) say where a component without a position is drawn.

## Layout

::: simulatte.layout.Layout

::: simulatte.layout.ResolvedLayout

::: simulatte.layout.LayoutBundle

::: simulatte.layout.reresolve_presentation

::: simulatte.layout.PresentationResult

::: simulatte.layout.finalize_layout


## Geometry and networks

Lengths are in metres and speeds in metres per unit of simulation time. A network is declared once, before
the run starts, with `env.layout.set_network(...)` and one of `Explicit`, `Lattice` or `Lanes`. The
[network declarations](../intralogistics/reference/network-declarations.md) reference states the rules of each,
and [layout files](../intralogistics/reference/layout-files.md) the format that `Layout.save` writes. The graph
that `Explicit` takes is made of [`Node`, `Arc` and `LayoutGraph`](intralogistics/routing.md#graph).

::: simulatte.layout.Point

::: simulatte.layout.Footprint

::: simulatte.layout.Grid

::: simulatte.layout.Port

::: simulatte.layout.Connector

::: simulatte.layout.Explicit

::: simulatte.layout.Lattice

::: simulatte.layout.Lanes

::: simulatte.layout.NetworkOverride


## Handles

A component takes handles of its own environment's layout, never a concrete graph or node: `layout.graph()`,
`layout.node(id)`, `layout.node_at(address)` and `layout.port(entity, name)` return them.

::: simulatte.layout.Address

::: simulatte.layout.NodeRef

::: simulatte.layout.PortRef

::: simulatte.layout.GraphRef

::: simulatte.layout.ValueRef


## Limits and errors

::: simulatte.layout.LayoutLimits

::: simulatte.layout.LayoutError

::: simulatte.layout.LayoutNotReady

::: simulatte.layout.LayoutDiagnostic
