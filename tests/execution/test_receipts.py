"""The credit of a fragment is distinct from the visibility of its segment."""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
from pathlib import Path

import pytest

from simulatte.execution import schema
from simulatte.execution.protocol import MAX_FRAGMENT
from simulatte.execution.publication import assemble
from tests.execution.test_schema import request
from tests.execution.test_store import api as store_api


def api():
    assert importlib.util.find_spec("simulatte.execution.receipts"), "segment receiver missing"
    return importlib.import_module("simulatte.execution.receipts")


def descriptor(data, **changes):
    return {
        "id": "segment-1",
        "stream": "trace",
        "sequence": 1,
        "offset": 0,
        "length": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    } | changes


def setup(tmp_path):
    store = store_api().RunStore.open(tmp_path / ".simulatte")
    key = store.assign(request(schema), store.create_revision({"source": "a"}))
    return store, key


def on_write(monkeypatch, result):
    """Pass the count of each write to a staged segment through ``result``, whose value the receiver sees."""
    original = Path.open

    def open_file(path, *args, **kwargs):
        file = original(path, *args, **kwargs)
        if path.suffix == ".segment":
            write = file.write
            monkeypatch.setattr(file, "write", lambda data: result(write(data)))
        return file

    monkeypatch.setattr(Path, "open", open_file)


def test_large_segment_has_fragment_credit_but_no_partial_visibility(tmp_path):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        data = b"x" * (17 * MAX_FRAGMENT + 3)
        desc = descriptor(data)
        for offset in range(0, len(data), MAX_FRAGMENT):
            receipt = receiver.receive(desc, offset, data[offset : offset + MAX_FRAGMENT])
            assert receipt.offset == offset
            assert receipt.length == len(data[offset : offset + MAX_FRAGMENT])
            assert receipt.segment_complete == (offset + receipt.length == len(data))
            if not receipt.segment_complete:
                assert receiver.prefix() is None
                with pytest.raises(KeyError):
                    receiver.segment_path(desc["id"])
        prefix = receiver.prefix()
        assert prefix.length == len(data) and prefix.sha256 == desc["sha256"]
        assert receiver.segment_path(desc["id"]).read_bytes() == data
        with store._transaction() as db:
            assert db.execute("SELECT count(*) FROM uploads").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 1


def test_gaps_short_fragments_and_wrong_final_hash_never_publish(tmp_path):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        data = b"a" * MAX_FRAGMENT + b"b"
        desc = descriptor(data)
        with pytest.raises(ValueError):
            receiver.receive(desc, MAX_FRAGMENT, b"b")
        with pytest.raises(ValueError):
            receiver.receive(desc, 0, b"short")
        receiver.receive(desc, 0, data[:MAX_FRAGMENT])
        with pytest.raises(ValueError, match="hash"):
            receiver.receive(desc, MAX_FRAGMENT, b"c")
        assert receiver.prefix() is None


def test_cancel_during_disk_write_cannot_ack_or_publish(tmp_path, monkeypatch):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)

        def cancel(count):
            store.revoke(key, "cancelled")
            return count

        on_write(monkeypatch, cancel)
        with pytest.raises(store_api().StaleAttempt):
            receiver.receive(descriptor(b"abc"), 0, b"abc")
        with store._transaction() as db:
            assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM uploads").fetchone()[0] == 0


def test_failed_disk_write_cannot_ack(tmp_path, monkeypatch):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        on_write(monkeypatch, lambda count: (_ for _ in ()).throw(OSError("full")))
        with pytest.raises(OSError, match="full"):
            receiver.receive(descriptor(b"abc"), 0, b"abc")
        assert receiver.prefix() is None


def test_multiple_streams_keep_trace_prefix_offsets_and_digest(tmp_path):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        receiver.receive(descriptor(b"abc"), 0, b"abc")
        old = receiver.prefix()
        receiver.receive(descriptor(b"out", id="artifact", sequence=2, stream="artifact/results/data.txt"), 0, b"out")
        assert receiver.prefix() == old
        receiver.receive(descriptor(b"def", id="segment-3", sequence=3, offset=3), 0, b"def")
        new = receiver.prefix()
        assert old.length == 3 and new.length == 6
        assert new.sha256 == hashlib.sha256(b"abcdef").hexdigest()
        assemble(store, key, "trace", tmp_path / "joined", new.sha256)
        assert (tmp_path / "joined").read_bytes() == b"abcdef"
        with pytest.raises(KeyError):
            receiver.segment_path("missing")
        store.revoke(key, "cancelled")
        with pytest.raises(store_api().StaleAttempt):
            receiver.prefix()
        with pytest.raises(store_api().StaleAttempt):
            receiver.receive(descriptor(b"ghi", id="segment-4", sequence=4, offset=6), 0, b"ghi")


@pytest.mark.parametrize(
    "changes",
    [
        {"length": 0},
        {"length": (128 << 20) + 1},
        {"offset": 2**53 - 1},
        {"sequence": 0},
        {"sequence": True},
        {"id": ""},
        {"id": "x" * 4097},
        {"sha256": "wrong"},
        {"stream": "../escape"},
        {"stream": "artifact/../escape"},
        {"stream": "artifact/CON.txt"},
        {"stream": "artifact/a."},
        {"stream": "other"},
        {"unknown": 1},
    ],
)
def test_invalid_descriptor_is_rejected_before_any_upload(tmp_path, changes):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        with pytest.raises(ValueError):
            receiver.receive(descriptor(b"abc", **changes), 0, b"abc")
        assert list(receiver.root.iterdir()) == [receiver.root / "segments"]


def test_replacement_attempt_fences_receiver_during_disk_write(tmp_path, monkeypatch):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        replaced = []

        def replace(count):
            replaced.append(store.assign(request(schema), store.current_revision()))
            return count

        on_write(monkeypatch, replace)
        with pytest.raises(store_api().StaleAttempt):
            receiver.receive(descriptor(b"abc"), 0, b"abc")
        assert replaced
        with store._transaction() as db:
            assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 0
        new = m.SegmentReceiver(store, replaced[0])
        assert new.prefix() is None


@pytest.mark.parametrize("existing", ["file", "symlink"])
def test_existing_segment_file_is_not_overwritten_or_followed(tmp_path, existing):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        destination = m.segment_file(store, key.attempt_id, "segment-1")
        precious = destination if existing == "file" else tmp_path / "outside"
        precious.write_bytes(b"precious")
        if existing == "symlink":
            destination.symlink_to(precious)
        with pytest.raises(FileExistsError):
            receiver.receive(descriptor(b"abc"), 0, b"abc")
        assert precious.read_bytes() == b"precious"
        assert receiver.prefix() is None


def test_active_upload_rejects_other_descriptor_and_noncontiguous_fragment(tmp_path):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        data = b"a" * (2 * MAX_FRAGMENT) + b"b"
        desc = descriptor(data)
        receiver.receive(desc, 0, data[:MAX_FRAGMENT])
        with pytest.raises(ValueError, match="descriptor"):
            receiver.receive(desc | {"id": "other"}, MAX_FRAGMENT, data[:MAX_FRAGMENT])
        with pytest.raises(ValueError, match="gap"):
            receiver.receive(desc, 2 * MAX_FRAGMENT, b"b")
        assert receiver.prefix() is None


def test_short_disk_write_cannot_ack(tmp_path, monkeypatch):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        on_write(monkeypatch, lambda count: 0)
        with pytest.raises(OSError, match="Incomplete"):
            receiver.receive(descriptor(b"abc"), 0, b"abc")
        assert receiver.prefix() is None


@pytest.mark.parametrize("changes", [{"sequence": 1}, {"sequence": 3}, {"offset": 0}, {"offset": 4}])
def test_segment_out_of_its_turn_is_refused(tmp_path, changes):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        receiver.receive(descriptor(b"abc"), 0, b"abc")
        prefix = receiver.prefix()
        following = descriptor(b"def", id="second", sequence=2, offset=3)
        with pytest.raises(ValueError, match="gap"):
            receiver.receive(following | changes, 0, b"def")
        assert receiver.prefix() == prefix
        assert receiver.receive(following, 0, b"def").segment_complete


def test_finalizing_attempt_no_longer_accepts_segments(tmp_path):
    m = api()
    store, key = setup(tmp_path)
    with store:
        receiver = m.SegmentReceiver(store, key)
        receiver.receive(descriptor(b"abc"), 0, b"abc")
        prefix = receiver.prefix()
        for phase in ("preparing", "ready", "running", "finalizing"):
            store.transition(key, phase)
        with pytest.raises(ValueError, match="finalizing"):
            receiver.receive(descriptor(b"def", id="second", sequence=2, offset=3), 0, b"def")
        assert receiver.prefix() == prefix
