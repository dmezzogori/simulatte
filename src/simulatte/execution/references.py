"""Verified local data documents referenced by bounded worker control messages."""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path

from simulatte._wire import canonical_pack, freeze, unpack
from simulatte.execution.durability import replace_durable, sync_directory
from simulatte.execution.schema import _hash, _plain

MAX_DOCUMENT = 128 << 20
_KINDS = frozenset(("request", "model-info", "layout", "runtime"))
_WINDOWS = os.name == "nt"


def _identity(info):
    # Windows stat/lstat retain creation time in the deprecated ctime fields,
    # while modern CPython fstat reports metadata change time there. Birthtime
    # is comparable across both APIs, and every supported Python reports it on Windows.
    timestamp = getattr(info, "st_birthtime_ns", info.st_ctime_ns) if _WINDOWS else info.st_ctime_ns
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, timestamp


@contextmanager
def open_unchanged(path: Path, what: str, error=ValueError):
    """A regular file open for reading, and its ``lstat``; ``error`` when its path or bytes change meanwhile."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"{what} must be a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as file:
        opened = os.fstat(file.fileno())
        if _identity(opened) != _identity(before):
            raise error(f"{what} changed before reading")
        yield file, before
        after = os.fstat(file.fileno())
        if _identity(after) != _identity(before) or after.st_ctime_ns != opened.st_ctime_ns:
            raise error(f"{what} changed while reading")
    if _identity(path.lstat()) != _identity(before):
        raise error(f"{what} changed after reading")


def read_document(reference, kind):
    if not isinstance(reference, Mapping) or set(reference) != {"path", "length", "sha256"}:
        raise ValueError("Invalid document reference fields")
    length = reference["length"]
    if type(length) is not int or not 0 < length <= MAX_DOCUMENT:
        raise ValueError("Invalid document reference length")
    _hash(reference["sha256"])
    if type(reference["path"]) is not str or not Path(reference["path"]).is_absolute():
        raise ValueError("Document reference path must be absolute")
    path = Path(reference["path"])
    if path.resolve() != path:
        raise ValueError("Document must be a regular file without symlink components")
    with open_unchanged(path, "Document") as (file, before):
        if before.st_size != length:
            raise ValueError("Document length mismatch")
        data = file.read(length + 1)
    if len(data) != length or hashlib.sha256(data).hexdigest() != reference["sha256"]:
        raise ValueError("Document content hash/length mismatch")
    document = unpack(data)
    if (
        not isinstance(document, Mapping)
        or set(document) != {"schema", "kind", "value"}
        or type(document["schema"]) is not int
        or document["schema"] != 1
        or kind not in _KINDS
        or document["kind"] != kind
        or not isinstance(document["value"], Mapping)
    ):
        raise ValueError("Invalid document schema/kind/value")
    return _plain(document["value"])


def write_document(root: Path, kind: str, value: Mapping) -> dict:
    if kind not in _KINDS or not isinstance(value, Mapping):
        raise ValueError("Invalid document kind/value")
    data = canonical_pack(freeze({"schema": 1, "kind": kind, "value": value}))
    if len(data) > MAX_DOCUMENT:
        raise ValueError("Document exceeds segment limit")
    if root.is_symlink():
        raise ValueError("Document directory is a symlink")
    root.mkdir(parents=True, exist_ok=True)
    root = root.resolve()
    sync_directory(root.parent)
    digest = hashlib.sha256(data).hexdigest()
    path = root / (digest + ".msgpack")
    reference = {"path": str(path), "length": len(data), "sha256": digest}
    if path.exists() or path.is_symlink():
        read_document(reference, kind)
        return reference
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as file:
            temporary = Path(file.name)
            if file.write(data) != len(data):
                raise OSError("Incomplete document write")
            file.flush()
            os.fsync(file.fileno())
        temporary.chmod(0o444)
        replace_durable(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return reference
