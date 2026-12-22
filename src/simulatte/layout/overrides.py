"""Ordered exact-address and geometric property overrides on immutable definitions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from .dependencies import DependencyClosure
from .errors import LayoutDiagnostic, LayoutError
from .layers import ResolvedValues
from .network import GENERATED_KINDS, NetworkDefinitions
from .refs import Address


def _matches(definitions: NetworkDefinitions, target: Mapping[str, Any]) -> tuple[set[Address], set[Address]]:
    kind = target["kind"]
    if kind not in ("row", "column", "rectangle", "lane"):
        address = Address(target)
        canonical = definitions.aliases.get(address)
        return (
            {canonical} if canonical is not None else set(),
            {address} if address in definitions.edges else set(definitions.lineage.get(address, ())),
        )
    if kind == "lane":
        edges = {
            a for a, e in definitions.edges.items() if any(p.to_dict().get("lane") == target["id"] for p in e.lineage)
        }
        nodes = {n for a in edges for n in (definitions.edges[a].source, definitions.edges[a].target)}
        return nodes, edges
    if kind == "rectangle":
        xmin, ymin, xmax, ymax = target["bounds"]
        if xmin > xmax or ymin > ymax:
            raise LayoutError("override rectangle bounds must be ordered")
        nodes = {
            a for a, n in definitions.nodes.items() if xmin <= n.position.x <= xmax and ymin <= n.position.y <= ymax
        }
    else:
        index = "i" if kind == "column" else "j"
        nodes = {
            a for a in definitions.nodes if a.to_dict()["kind"] == "lattice" and a.to_dict()[index] == target[index]
        }
    edges = {a for a, e in definitions.edges.items() if e.source in nodes and e.target in nodes}
    return nodes, edges


def _declared_at(values: ResolvedValues, address: Address) -> tuple[str, ...]:
    """The path of the layers' value that declares the edge at `address`."""
    data = address.to_dict()
    if data["kind"] == "connector":
        return ("placements", data["entity"], "ports", data["port"], "connector")
    if data["kind"] == "lane_child":
        return ("network", "lanes", data["segment"]["lane"])
    if data["kind"] == "explicit_arc":
        ends = data["source"], data["target"]
        declaring = [
            i
            for i, arc in enumerate(values.explicit_data["network"]["arcs"])
            if (arc["direction"] != "backward" and (arc["source"], arc["target"]) == ends)
            or (arc["direction"] != "forward" and (arc["target"], arc["source"]) == ends)
        ]
        return ("network", "arcs", str(declaring[-1]))
    return ("network",)


def apply_overrides(
    values: ResolvedValues, definitions: NetworkDefinitions, dependencies: DependencyClosure
) -> tuple[NetworkDefinitions, tuple[LayoutDiagnostic, ...]]:
    """Apply the overrides in order. Each records its target as a physical read, and its properties when the target
    matches an element; one that matches none is a ``stale-override`` warning. An input that a generated edge needs
    and that a layer unset must be set by an override in the end."""
    nodes: dict[Address, Any] = dict(definitions.nodes)
    edges: dict[Address, Any] = dict(definitions.edges)
    diagnostics = []
    # The required inputs without a value, with the path of the override that unset them, or None: an edge without them.
    unset: dict[tuple[Address, str], tuple[str, ...] | None] = {
        (address, name): None
        for address, edge in edges.items()
        for name in ("enabled", "direction")
        if getattr(edge, name) is None
    }
    for i, record in enumerate(values.explicit_data.get("overrides", ())):
        path = ("overrides", str(i))
        if record["target"]["kind"] in GENERATED_KINDS:
            raise LayoutError(
                f"override {record['id']!r}: {record['target']['kind']} is a generated element and cannot be "
                f"targeted: {dict(record['target'])}",
                code="generated-override-target",
                path=(*path, "target"),
                stage=values.stage_of(path),
                target=record["id"],
            )
        dependencies.read(values, (*path, "target"))
        selected_nodes, selected_edges = _matches(definitions, record["target"])
        if not selected_nodes and not selected_edges:
            message = "override matches no network element"
            diagnostics.append(
                LayoutDiagnostic("stale-override", "warning", path, values.stage_of(path), record["id"], message)
            )
            continue
        dependencies.read(values, (*path, "properties"))
        for selected, mapping, properties in (
            (selected_nodes, nodes, ("enabled", "capacity")),
            (selected_edges, edges, ("enabled", "direction", "speed_limit", "passing")),
        ):
            for name in properties:
                leaf = values.at((*path, "properties", name), explicit=True)
                if leaf.state == "absent":
                    continue
                # Unsetting passing restores its default, as unsetting a speed limit clears it.
                value = False if name == "passing" and leaf.state == "unset" else leaf.value
                for address in selected:
                    if leaf.state == "unset" and name in ("enabled", "direction"):
                        unset[address, name] = (*path, "properties", name)
                    else:
                        unset.pop((address, name), None)
                    mapping[address] = replace(mapping[address], **{name: value})
    for (address, name), path in unset.items():
        edge = edges.get(address)
        if name == "enabled" or (
            edge is not None and edge.enabled and nodes[edge.source].enabled and nodes[edge.target].enabled
        ):
            path = path or (*_declared_at(values, address), name)
            raise LayoutError(
                f"required input is unset: {'/'.join(path)}",
                code="required-input",
                path=path,
                stage=values.stage_of(path),
            )
    return replace(definitions, nodes=nodes, edges=edges), tuple(diagnostics)
