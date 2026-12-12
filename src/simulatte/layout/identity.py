"""layout-hash-v1: domain-separated, canonical immutable layout identities."""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import math
from typing import Any

from simulatte._wire import canonical_pack, escape_key, freeze
from .errors import LayoutError

ALGORITHMS = {"auto": "layered-v1", "network": "network-v1", "hash": "layout-hash-v1"}
"""The algorithms of a bundle; ``auto`` is ``layered-v2`` or ``layered-v3`` instead when a target needs it."""
AUTO_ALGORITHMS = ("layered-v1", "layered-v2", "layered-v3")
"""The names of the automatic placement: ``layered-v3`` exactly when a target is of a kind of 0.19.0, else
``layered-v2`` exactly when a target carries ``size`` or ``node_ids`` (studio map spec §6.5), else ``layered-v1``, so
every other bundle keeps its name and its hashes."""
_GEOMETRY = frozenset(
    {
        "position",
        "approach",
        "bounds",
        "origin",
        "graph_position",
        "vertices",
        "dx",
        "dy",
        "x",
        "y",
        "z",
        "width",
        "depth",
        "height",
        "clearance",
        "rotation",
        "speed_limit",
        "approach_margin",
        "max_distance",
        "block_length",
        "length",
    }
)


def normalize(value: Any, path: tuple[str, ...] = (), *, canonical: bool = True) -> Any:
    """Materialize float64 geometry; canonical reads also normalize angles/zero/maps.

    Author layers use ``canonical=False`` to retain angles, signed zero and map
    insertion order. Tombstones and significant list order survive both modes.
    """
    if isinstance(value, Mapping):
        keys = sorted(value, key=escape_key) if canonical else value
        return {key: normalize(value[key], (*path, key), canonical=canonical) for key in keys}
    if isinstance(value, (tuple, list)):
        return [normalize(item, path, canonical=canonical) for item in value]
    if type(value) in (int, float):
        if not math.isfinite(value):
            raise LayoutError("layout numbers must be finite")
        if path and path[-1] in {"capacity", "neighbors", "i", "j", "index", "vertex", "row", "column", "code_count"}:
            if value != int(value):
                raise LayoutError("layout counts and indices must be integers")
            return int(value)
        # a target's size (layered-v2) is a pair of lengths and its outline (layered-v3) four points: 2 and 2.0 must
        # hash alike, as a JSON round trip in JavaScript writes 2.0 as 2
        if any(key in _GEOMETRY for key in path) or (
            len(path) >= 3 and path[-1] in ("size", "outline") and path[-3] == "targets"
        ):
            value = float(value)
            if canonical and path and path[-1] == "rotation":
                value %= 360
        return 0.0 if canonical and type(value) is float and value == 0 else value
    return value


def normalized_query(
    descriptor: Mapping[str, Any],
    observed: Mapping[str, Any],
    *,
    origin: str = "model",
    targets: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    path = tuple(descriptor["path"])
    desc = normalize(descriptor)
    if "default" in desc:
        desc["default"] = normalize(desc["default"], path)
    obs = normalize(observed)
    if "value" in obs:
        obs["value"] = normalize(obs["value"], path)
    if origin == "network" and descriptor["kind"] == "selection" and tuple(descriptor["path"]) == ("placements",):
        # The compiler's candidate universe is the saved static target set. A first
        # purely visual declaration does not add a model target or physical flag.
        obs["state"] = "present"
        obs["members"] = sorted(targets or {})
        absent = (
            {"state": "absent", "value": None}
            if descriptor["predicate"] == "obstacle"
            else {"state": "absent", "ports": {}}
        )
        obs["flags"] = {key: obs["flags"].get(key, dict(absent)) for key in obs["members"]}
    return {"descriptor": desc, "observed": obs}


def layout_hash(domain: str, data: Any) -> str:
    return hashlib.blake2b(
        b"layout-hash-v1\0" + domain.encode("ascii") + b"\0" + canonical_pack(freeze(normalize(data))), digest_size=32
    ).hexdigest()


def hash_inputs(data: Mapping[str, Any]) -> dict[str, Any]:
    base = {"schema_version": data["schema_version"], "algorithms": data["algorithms"]}
    queries = {}
    for query in data["dependencies"]["queries"]:
        item = normalized_query(
            query["descriptor"], query["observed"], origin=query["origin"], targets=query["targets"]
        )
        queries[canonical_pack(freeze(item))] = item
    network = data["network"]
    return {
        "full": {
            **base,
            "resolved": data["resolved"],
            "targets": data["targets"],
            "network": network,
            "aliases": data["aliases"],
        },
        "physical": {
            **base,
            "queries": [queries[key] for key in sorted(queries)],
            "graph": None if network is None else network["graph"],
            "bindings": data["dependencies"]["bindings"],
        },
        "layers": {
            **base,
            "layers": data["layers"],
            "stages": data["stages"],
            "topology": data["topology"],
            "targets": data["targets"],
            "dependencies": data["dependencies"],
            "leaves": data["leaves"],
        },
    }


def hashes(data: Mapping[str, Any]) -> dict[str, str]:
    return {f"{name}_hash": layout_hash(name, payload) for name, payload in hash_inputs(data).items()}
