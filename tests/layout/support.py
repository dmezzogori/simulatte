"""What the tests of the preparation and of its dependency record share."""

from __future__ import annotations

from collections import defaultdict
from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

from simulatte.layout.dependencies import DependencyClosure, evaluate_query
from simulatte.layout.identity import hash_inputs
from simulatte.layout.layers import FileLayer, ResolvedValues, _thaw
from simulatte.layout.lifecycle import PreparationCoordinator


def coordinator(
    env: Any = None,
    *,
    file_layer: FileLayer | None = None,
    target_provider: Any = None,
    network_builder: Any = None,
    graph_of: Any = None,
    node_resolver: Any = None,
    validate: Any = None,
    bind: Any = None,
    finalize: Any = None,
) -> PreparationCoordinator:
    """The coordinator of a stand-in for the layout, whose steps are the functions given; a step without one does
    nothing, and the result of the preparation is then its values."""
    layout: Any = SimpleNamespace(env=SimpleNamespace(_scheduling_blocked=nullcontext) if env is None else env)
    engine = PreparationCoordinator(layout, file_layer or FileLayer({"schema_version": "1.0"}))
    layout._targets = target_provider or (lambda: engine._targets)
    layout._build_network = network_builder or (lambda values, closure: None)
    layout._graph_of = graph_of or (lambda network: network)
    layout._resolve_node = node_resolver
    layout._validate = lambda engine: (validate(engine) if validate else None) or engine.values
    layout._bind = lambda: bind(engine) if bind else None
    layout._finalize = finalize or (lambda engine: engine.values)
    return engine


def recorded(closure: DependencyClosure, values: ResolvedValues) -> bool:
    """Whether every query of `closure` has recorded exactly what it reads in `values`: unlike ``changed``, which allows
    new members of a network selection, this compares them too."""
    return all(evaluate_query(values, query.descriptor) == _thaw(query.observed) for query in closure.queries)


def physical_identity(closure: DependencyClosure) -> dict[str, Any]:
    """What the physical hash of a bundle takes from `closure`."""
    return hash_inputs(defaultdict(dict, dependencies=closure.to_dict(), network=None))["physical"]
