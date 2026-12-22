"""Bounded JSON loading and atomic author-layer persistence."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .errors import LayoutError
from .layers import FileLayer
from .schema import layout_version
from .types import LayoutLimits


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise LayoutError(f"duplicate JSON key: {key!r}", code="schema-error")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise LayoutError(f"JSON numbers must be finite: {value}", code="schema-error")


def load_layout(path: str | Path, *, limits: LayoutLimits = LayoutLimits()) -> FileLayer:
    with Path(path).open("rb") as stream:
        raw = stream.read(limits.max_file_bytes + 1)
    return parse_layout(raw, limits=limits)


def parse_layout(raw: bytes, *, limits: LayoutLimits = LayoutLimits()) -> FileLayer:
    """Validate captured bytes without reading mutable project files again."""
    if len(raw) > limits.max_file_bytes:
        raise LayoutError(f"max_file_bytes exceeded ({limits.max_file_bytes})", code="schema-error")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LayoutError("layout JSON must be UTF-8", code="schema-error") from exc
    try:
        data = json.loads(text, object_pairs_hook=_object, parse_constant=_constant)
    except RecursionError as exc:  # deeper than the reader can nest; FileLayer checks the limit on the rest
        raise LayoutError(f"max_nesting exceeded ({limits.max_nesting})", code="schema-error") from exc
    except ValueError as exc:
        if isinstance(exc, LayoutError):
            raise
        raise LayoutError(f"invalid layout JSON: {exc}", code="schema-error") from exc
    layer = FileLayer(data, max_nesting=limits.max_nesting)
    if len(layer.data.get("placements", {})) > limits.max_placements:
        raise LayoutError(f"max_placements exceeded ({limits.max_placements})", code="schema-error")
    return layer


def save_layout(path: str | Path, layer: FileLayer) -> None:
    """Save only author data using shortest round-trip floats and atomic replacement.

    The file is schema 1.1 when it uses a 1.1 field and schema 1.0 otherwise."""
    path = Path(path)
    data = layer.to_dict()
    data["schema_version"] = layout_version(data)
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
