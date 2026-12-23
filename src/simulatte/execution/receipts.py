"""The segments of a running attempt, stored in the order in which its worker sends them.

A running attempt does not survive its coordinator: opening the store marks it as lost and removes what it staged. So
the state of the transfer is in memory, and the files of the segments are not synced. The publication and Studio read
a segment once it has its row in the store's ``receipts``, which is written when the segment is complete. The slot that
ran the attempt removes the files after its end.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from simulatte._wire import MAX_SAFE_INT
from simulatte.execution.protocol import MAX_FRAGMENT
from simulatte.execution.schema import AttemptKey, _hash
from simulatte.execution.snapshot import _path as portable_path
from simulatte.execution.store import RunStore, _directory

_FIELDS = frozenset(("id", "stream", "sequence", "offset", "length", "sha256"))


@dataclass(frozen=True, slots=True)
class FragmentReceipt:
    id: str
    offset: int
    length: int
    sha256: str
    segment_complete: bool


@dataclass(frozen=True, slots=True)
class Prefix:
    """What is stored of a trace: the sequence number of its last segment, and the bytes up to that segment's end."""

    generation: int
    length: int
    sha256: str


def validate_descriptor(data: dict) -> dict:
    if set(data) != _FIELDS:
        raise ValueError("Invalid segment descriptor fields")
    for name in ("id", "stream"):
        if type(data[name]) is not str or not data[name] or len(data[name].encode("utf-8")) > 4096:
            raise ValueError("Invalid segment descriptor text")
    for name in ("sequence", "offset", "length"):
        if type(data[name]) is not int or not 0 <= data[name] <= MAX_SAFE_INT:
            raise ValueError("Invalid segment descriptor integer")
    if data["sequence"] == 0 or not 0 < data["length"] <= 128 << 20:
        raise ValueError("Invalid segment descriptor size/sequence")
    if data["offset"] + data["length"] > MAX_SAFE_INT:
        raise ValueError("Invalid segment descriptor extent")
    _hash(data["sha256"])
    stream = data["stream"]
    if stream != "trace":
        portable_path(stream)
        if not (
            stream.startswith("artifact/")
            or stream
            in (
                "metadata/resolved-manifest",
                "metadata/model-info",
                "metadata/result-proposal",
            )
        ):
            raise ValueError("Invalid artifact stream path")
    return dict(data)


def segment_file(store: RunStore, attempt: str, identity: str) -> Path:
    """The staged file of a segment. The worker chooses the id, so the name is its hash."""
    name = hashlib.sha256(identity.encode("utf-8")).hexdigest() + ".segment"
    return store.root / "staging" / attempt / "segments" / name


class SegmentReceiver:
    """Stores the fragments of one attempt and answers each with the receipt that returns its credit.

    A fragment has ``MAX_FRAGMENT`` bytes, except the last one of a segment. Each comes once and in its turn: the
    sender repeats only what its own channel refused, and a lost channel ends the attempt.
    """

    def __init__(self, store: RunStore, key: AttemptKey):
        store.require_active(key)
        self.store, self.key = store, key
        self.root = store.root / "staging" / key.attempt_id
        _directory(self.root / "segments")
        self._current: dict | None = None  # The descriptor of the segment that is arriving.
        self._written = 0  # Its bytes so far, and their hash.
        self._digest = hashlib.sha256()
        self._sequence = 0  # The last complete segment, and the bytes that each stream has with it.
        self._extents: dict[str, int] = {}
        self._trace = hashlib.sha256()
        self._prefix: Prefix | None = None

    def prefix(self) -> Prefix | None:
        self.store.require_active(self.key)
        return self._prefix

    def segment_path(self, identity: str) -> Path:
        """The file of a complete segment; ``KeyError`` while it is not complete."""
        with self.store._transaction() as db:
            self.store._require_active(db, self.key)
            row = db.execute(
                "SELECT 1 FROM receipts WHERE attempt=? AND id=?", (self.key.attempt_id, identity)
            ).fetchone()
        if row is None:
            raise KeyError(identity)
        return segment_file(self.store, self.key.attempt_id, identity)

    def receive(self, descriptor: dict, offset: int, payload: bytes) -> FragmentReceipt:
        if self._current is None:
            segment = validate_descriptor(descriptor)
            expected = self._sequence + 1, self._extents.get(segment["stream"], 0)
            if (segment["sequence"], segment["offset"]) != expected:
                raise ValueError("Segment gap or out-of-order fragment")
            self._current, self._written, self._digest = segment, 0, hashlib.sha256()
        segment = self._current
        if descriptor != segment:
            raise ValueError("Conflicting active segment descriptor")
        if offset != self._written or len(payload) != min(MAX_FRAGMENT, segment["length"] - offset):
            raise ValueError("Fragment gap or invalid length")
        with segment_file(self.store, self.key.attempt_id, segment["id"]).open("ab" if offset else "xb") as file:
            if file.write(payload) != len(payload):
                raise OSError("Incomplete fragment write")
        self._written += len(payload)
        self._digest.update(payload)
        if segment["stream"] == "trace":
            self._trace.update(payload)
        complete = self._written == segment["length"]
        if complete:
            self._complete(segment)
        return FragmentReceipt(segment["id"], offset, len(payload), segment["sha256"], complete)

    def _complete(self, segment: dict) -> None:
        if self._digest.hexdigest() != segment["sha256"]:
            raise ValueError("Segment content hash mismatch")
        stream, end = segment["stream"], segment["offset"] + segment["length"]
        prefix = Prefix(segment["sequence"], end, self._trace.hexdigest()) if stream == "trace" else None
        with self.store._transaction() as db:
            if self.store._require_active(db, self.key)["status"] == "finalizing":
                raise ValueError("Attempt is finalizing; segment writes are closed")
            db.execute(
                "INSERT INTO receipts VALUES (:attempt,:id,:sequence,:stream,:offset,:length,:sha256,:prefix)",
                {**segment, "attempt": self.key.attempt_id, "prefix": None if prefix is None else prefix.sha256},
            )
        self._current, self._sequence, self._extents[stream] = None, segment["sequence"], end
        self._prefix = prefix or self._prefix
