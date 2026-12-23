"""The files that hold what the worker has recorded until the coordinator has stored it, within a quota.

The spool ends with its worker, so its files are not synced.
"""

from __future__ import annotations

import hashlib
import math
import os
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from simulatte._wire import MAX_SAFE_INT
from simulatte.execution.control import Control


class SpoolExhausted(OSError):
    code = "disk_full"
    reason = "spool_unreclaimable"


@dataclass(frozen=True, slots=True)
class Segment:
    id: str
    stream: str
    sequence: int
    offset: int
    length: int
    sha256: str
    path: Path

    def to_dict(self):
        return {
            "id": self.id,
            "stream": self.stream,
            "sequence": self.sequence,
            "offset": self.offset,
            "length": self.length,
            "sha256": self.sha256,
        }


class Reservation:
    def __init__(self, spool: Spool, path: Path, file, size: int):
        self.spool, self.path, self.file, self.size = spool, path, file, size
        self.written = 0
        self.digest = hashlib.sha256()
        self.closed = False

    def write(self, data: bytes) -> int:
        if self.closed:
            raise ValueError("Reservation already closed")
        extra = max(0, self.written + len(data) - self.size)
        self.spool._grow(self, extra)
        count = self.file.write(data)
        if count != len(data):
            raise OSError("Incomplete spool write")
        self.digest.update(data)
        self.written += count
        return count

    def abort(self) -> None:
        if self.closed:
            return
        close_error = None
        try:
            self.file.close()
        except OSError as error:
            close_error = error
        self.path.unlink(missing_ok=True)
        with self.spool._condition:
            self.spool._bytes -= self.size
            self.spool._files -= 1
            self.closed = True
            self.spool._condition.notify_all()
        if close_error is not None:
            raise close_error


class Spool:
    def __init__(
        self,
        root: Path,
        *,
        max_bytes=256 << 20,
        max_files=1024,
        max_segment_bytes=128 << 20,
        control: Control | None = None,
        clock=time.monotonic,
        ack_timeout=60,
    ):
        limits = (max_bytes, max_files, max_segment_bytes)
        if (
            any(type(value) is not int or value <= 0 for value in limits)
            or type(ack_timeout) not in (int, float)
            or not math.isfinite(ack_timeout)
            or ack_timeout <= 0
        ):
            raise ValueError("Invalid spool limit")
        if max_bytes > 256 << 20 or max_files > 1024 or max_segment_bytes > 128 << 20:
            raise ValueError("Spool limits exceed the worker protocol bounds")
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=False)
        self.max_bytes, self.max_files = max_bytes, max_files
        self.max_segment_bytes = min(max_segment_bytes, max_bytes)
        self.control = control or Control()
        self.clock, self.ack_timeout = clock, ack_timeout
        self._condition = threading.Condition()
        self._bytes = self._files = self._peak_bytes = self._peak_files = self._waiting = 0
        self._last_ack = clock()
        self._sequence = 0
        self._segments: deque[Segment] = deque()

    def _credit(self, size: int, files: int) -> None:
        if self.control.failure is not None:
            raise self.control.failure
        blocked_since = self.clock()
        counted = False
        try:
            while self._bytes + size > self.max_bytes or self._files + files > self.max_files:
                if not counted:
                    self._waiting += 1
                    counted = True
                self.control.check()
                if self.clock() - max(blocked_since, self._last_ack) >= self.ack_timeout:
                    raise SpoolExhausted("No durable ACK while spool quota is blocked")
                self._condition.wait(0.05)
            self._bytes += size
            self._files += files
            self._peak_bytes = max(self._peak_bytes, self._bytes)
            self._peak_files = max(self._peak_files, self._files)
        finally:
            if counted:
                self._waiting -= 1

    def reserve(self, size: int = 0) -> Reservation:
        if type(size) is not int or not 0 <= size <= self.max_segment_bytes:
            raise ValueError("Required segment exceeds spool limit")
        with self._condition:
            self._credit(size, 1)
            descriptor = None
            name = None
            try:
                descriptor, name = tempfile.mkstemp(dir=self.root, suffix=".segment")
                file = os.fdopen(descriptor, "wb")
            except BaseException:
                if descriptor is not None:
                    os.close(descriptor)
                if name is not None:
                    Path(name).unlink(missing_ok=True)
                self._bytes -= size
                self._files -= 1
                self._condition.notify_all()
                raise
            return Reservation(self, Path(name), file, size)

    def _grow(self, reservation: Reservation, extra: int) -> None:
        if reservation.size + extra > self.max_segment_bytes:
            raise ValueError("Required segment exceeds spool limit")
        with self._condition:
            self._credit(extra, 0)
            reservation.size += extra

    def commit(self, reservation: Reservation, *, stream: str, offset: int) -> Segment:
        if reservation.spool is not self or reservation.closed or reservation.written != reservation.size:
            raise ValueError("Invalid spool reservation")
        if type(offset) is not int or not 0 <= offset <= MAX_SAFE_INT - reservation.size:
            raise ValueError("Invalid segment offset")
        if not isinstance(stream, str) or not stream or len(stream.encode("utf-8")) > 4096:
            raise ValueError("Invalid segment stream")
        if reservation.size == 0:
            raise ValueError("Empty segments are not published")
        try:
            reservation.file.close()
            with self._condition:
                sequence = self._sequence + 1
                if sequence > MAX_SAFE_INT:
                    raise ValueError("Segment sequence exhausted")
                digest, name = reservation.digest.hexdigest(), f"segment-{sequence}"
                segment = Segment(name, stream, sequence, offset, reservation.size, digest, reservation.path)
                self._segments.append(segment)
                self._sequence = sequence
                reservation.closed = True
                return segment
        except BaseException:
            reservation.abort()
            raise

    def ready(self) -> tuple[Segment, ...]:
        with self._condition:
            return tuple(self._segments)

    def note_progress(self) -> None:
        """A part of the oldest segment is stored: its file stays, but the coordinator is alive."""
        with self._condition:
            self._last_ack = self.clock()

    def ack(self, identity: str, digest: str) -> None:
        """Remove the oldest segment, which the coordinator has stored."""
        with self._condition:
            segment = self._segments[0] if self._segments else None
            if segment is None or (identity, digest) != (segment.id, segment.sha256):
                raise ValueError("Segment ACK without the id and digest of the oldest segment")
            segment.path.unlink()
            self._segments.popleft()
            self._bytes -= segment.length
            self._files -= 1
            self._last_ack = self.clock()
            self._condition.notify_all()

    def stats(self) -> dict:
        with self._condition:
            return {
                "bytes": self._bytes,
                "files": self._files,
                "peak_bytes": self._peak_bytes,
                "peak_files": self._peak_files,
                "backpressure": self._waiting > 0,
            }
