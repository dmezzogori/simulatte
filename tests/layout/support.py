"""What the tests of the preparation and of its dependency record share."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from simulatte.layout.dependencies import DependencyClosure, evaluate_query
from simulatte.layout.identity import hash_inputs
from simulatte.layout.layers import ResolvedValues, _thaw


def recorded(closure: DependencyClosure, values: ResolvedValues) -> bool:
    """Whether every query of `closure` has recorded exactly what it reads in `values`: unlike ``changed``, which allows
    new members of a network selection, this compares them too."""
    return all(evaluate_query(values, query.descriptor) == _thaw(query.observed) for query in closure.queries)


def physical_identity(closure: DependencyClosure) -> dict[str, Any]:
    """What the physical hash of a bundle takes from `closure`."""
    return hash_inputs(defaultdict(dict, dependencies=closure.to_dict(), network=None))["physical"]
