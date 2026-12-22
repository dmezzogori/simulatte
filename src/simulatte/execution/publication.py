"""Verify private staging, then publish through one fenced SQLite visibility point."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import time
from typing import Any

from simulatte._wire import canonical_pack, freeze
from simulatte.execution.durability import replace_durable, sync_directory
from simulatte.execution.protocol import MAX_FRAGMENT
from simulatte.execution.receipts import segment_file
from simulatte.execution.schema import AttemptKey, ResolvedManifest, _hash, _mapping, _plain
from simulatte.execution.snapshot import _path as portable_path
from simulatte.execution.store import RunStore, _blob, _directory


@dataclass(frozen=True, slots=True, kw_only=True)
class ResultProposal:
    trace_sha256: str
    simulation_manifest: Mapping[str, Any]
    resolved_manifest: ResolvedManifest
    fingerprint: Mapping[str, Any]
    artifacts: tuple[Mapping[str, Any], ...]
    final_imports: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        _hash(self.trace_sha256)
        object.__setattr__(self, "final_imports", _mapping(self.final_imports))
        object.__setattr__(self, "simulation_manifest", _mapping(self.simulation_manifest))
        object.__setattr__(self, "fingerprint", _mapping(self.fingerprint))
        paths = set()
        for item in self.artifacts:
            if set(item) != {"path", "length", "sha256"}:
                raise ValueError("Invalid artifact descriptor")
            path = portable_path(item["path"])
            if path.casefold() in paths:
                raise ValueError("Duplicate/colliding artifact path")
            paths.add(path.casefold())
            if type(item["length"]) is not int or item["length"] < 0:
                raise ValueError("Invalid artifact length")
            _hash(item["sha256"])
        object.__setattr__(self, "artifacts", tuple(_mapping(dict(item)) for item in self.artifacts))


@dataclass(frozen=True, slots=True)
class PublishedResult:
    key: AttemptKey
    path: Path
    manifest: Mapping[str, Any]
    fingerprint: Mapping[str, Any]


def _sync(file) -> None:
    file.flush()
    os.fsync(file.fileno())


def assemble(
    store: RunStore, key: AttemptKey, stream: str, destination: Path, sha256: str, length: int | None = None
) -> None:
    """Join the stored segments of ``stream`` in the new file ``destination``, checking each of them and the whole."""
    with store._transaction() as db:
        store._require_active(db, key)
        receipts = db.execute(
            "SELECT * FROM receipts WHERE attempt=? AND stream=? ORDER BY sequence", (key.attempt_id, stream)
        ).fetchall()
    _directory(destination.parent)
    whole, written = hashlib.sha256(), 0
    with destination.open("xb") as file:
        for receipt in receipts:
            start, digest = written, hashlib.sha256()
            with segment_file(store, key.attempt_id, receipt["id"]).open("rb") as segment:
                while data := segment.read(MAX_FRAGMENT):
                    digest.update(data)
                    whole.update(data)
                    written += file.write(data)
            stored = (start, written - start, digest.hexdigest())
            if stored != (receipt["offset"], receipt["length"], receipt["sha256"]):
                raise ValueError("Artifact segment hash/length mismatch")
        if whole.hexdigest() != sha256 or length not in (None, written):
            raise ValueError("Artifact concatenation hash/length mismatch")
        _sync(file)


def publish(
    store: RunStore, key: AttemptKey, proposal: ResultProposal, *, checkpoint=lambda stage: None
) -> PublishedResult:
    """Caller must have observed child exit and successful descendant cleanup.

    Failed staging/renamed directories are intentionally left unindexed for
    recovery. No automatic retry can adopt them or overwrite immutable results.
    """
    with store._transaction() as db:
        if store._require_active(db, key)["status"] != "finalizing":
            raise ValueError("Attempt is not finalizing")
        if db.execute("SELECT 1 FROM uploads WHERE attempt=?", (key.attempt_id,)).fetchone():
            raise ValueError("Attempt has incomplete artifact uploads")
        count, first, last = db.execute(
            "SELECT COUNT(*),MIN(sequence),MAX(sequence) FROM receipts WHERE attempt=?",
            (key.attempt_id,),
        ).fetchone()
        if count and (first != 1 or last != count):
            raise ValueError("Noncontiguous segment receipts")
        streams = {
            row[0] for row in db.execute("SELECT DISTINCT stream FROM receipts WHERE attempt=?", (key.attempt_id,))
        }
    request = store.request(key.request_id)
    output_root = store.root / "staging" / key.attempt_id / "publish"
    if output_root.exists() or output_root.is_symlink():
        raise ValueError("Publication staging already exists")
    _directory(output_root)
    if "trace" not in streams:
        raise ValueError("Missing trace receipt")
    expected_artifacts = {"artifact/" + str(item["path"]): item for item in proposal.artifacts}
    if set(stream for stream in streams if stream.startswith("artifact/")) - set(expected_artifacts):
        raise ValueError("Undeclared artifact stream")
    for stream, item in expected_artifacts.items():
        if stream not in streams and item["length"]:
            raise ValueError("Missing artifact stream")

    trace_path = output_root / "run.simtrace"
    assemble(store, key, "trace", trace_path, proposal.trace_sha256)
    from simulatte.trace import Trace

    trace = Trace.open(trace_path)
    trace.check()
    verification = trace.verify()
    if verification is not True and not (request.level == "kpi" and verification == "not_verifiable"):
        raise ValueError("Trace semantic fingerprint mismatch")
    if trace.outcome != "completed" or trace.level != request.level or trace.fingerprint is None:
        raise ValueError("Trace outcome/recording level mismatch")
    fingerprint = {"digest": trace.fingerprint.digest, "kpis": dict(trace.fingerprint.kpis)}
    if canonical_pack(freeze(fingerprint)) != canonical_pack(_mapping(proposal.fingerprint)):
        raise ValueError("Trace fingerprint proposal mismatch")
    if canonical_pack(trace.manifest) != canonical_pack(_mapping(proposal.simulation_manifest)):
        raise ValueError("Trace manifest proposal mismatch")
    execution: Any = trace.execution
    if execution is None or execution["header"]["request_id"] != key.request_id:
        raise ValueError("Trace execution request mismatch")
    if canonical_pack(execution["initial"]["resolved"]) != _blob(proposal.resolved_manifest.to_dict()):
        raise ValueError("Trace resolved execution manifest mismatch")
    expected_reason = "horizon" if request.stopping["type"] == "horizon" else "drained"
    if execution["footer"]["termination"] != expected_reason:
        raise ValueError("Trace execution termination mismatch")
    for name, expected in (
        ("seed", str(request.seed)),
        ("parameters", request.parameters),
        ("stopping_policy", request.stopping),
    ):
        if canonical_pack(freeze(trace.manifest.get(name))) != canonical_pack(freeze(expected)):
            raise ValueError(f"Trace requested {name} mismatch")
    for stream, item in expected_artifacts.items():
        assemble(store, key, stream, output_root / "artifacts" / item["path"], item["sha256"], item["length"])
    checkpoint("verified")
    store.require_active(key)
    manifest = {
        "schema": 1,
        "request": request.to_dict(),
        "resolved": proposal.resolved_manifest.to_dict(),
        "final_imports": _plain(proposal.final_imports),
        "simulation": _plain(proposal.simulation_manifest),
        "trace_sha256": proposal.trace_sha256,
        "verification": verification,
        "artifacts": _plain(proposal.artifacts),
    }
    with (output_root / "manifest.msgpack").open("xb") as file:
        file.write(_blob(manifest))
        _sync(file)
    sync_directory(output_root)
    checkpoint("staged")
    store.require_active(key)
    destination = store.root / "results" / key.attempt_id
    if destination.exists() or destination.is_symlink():
        raise ValueError("Immutable result already exists")
    replace_durable(output_root, destination)
    checkpoint("renamed")
    checkpoint("before_commit")
    with store._transaction() as db:
        if store._require_active(db, key)["status"] != "finalizing":
            raise ValueError("Attempt left finalizing state")
        db.execute(
            "INSERT INTO results VALUES (?,?,?,?)", (key.attempt_id, _blob(manifest), _blob(fingerprint), time.time())
        )
        for name, value in fingerprint["kpis"].items():
            db.execute("INSERT INTO kpis VALUES (?,?,?)", (key.attempt_id, name, _blob(value)))
        for item in proposal.artifacts:
            db.execute(
                "INSERT INTO artifacts VALUES (?,?,?,?)", (key.attempt_id, item["path"], item["length"], item["sha256"])
            )
        store._end_attempt(db, key.attempt_id, "succeeded", {})
    checkpoint("committed")
    return PublishedResult(key, destination, _mapping(manifest), _mapping(fingerprint))
