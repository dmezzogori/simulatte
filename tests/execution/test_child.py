"""Private child dispatch and terminal messages, with data-only inspection fixtures."""

import socket
import threading

import pytest

from simulatte.execution import bootstrap, child, driver, runtime
from simulatte.execution.control import Control
from simulatte.execution.references import read_document, write_document
from simulatte.execution.schema import AttemptKey, InspectionRequest, _plain
from simulatte.execution.transport import FramedChannel
from tests.execution._worker_harness import inspection, terminal


@pytest.mark.parametrize(
    "mode",
    [
        "success",
        "error",
        "cancel",
        "stale_cancel",
        "ready",
        "unsupported",
        "bad_control",
        "ack",
        "deadline",
        "bad_timeout",
        "bad_initial",
        "disconnect",
        "malformed_control",
        "idle",
    ],
)
def test_private_child_terminal_and_control_fences(tmp_path, monkeypatch, mode):
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    entered, release = threading.Event(), threading.Event()
    control = Control()
    monkeypatch.setattr(child, "Control", lambda: control)

    def inspect(config):
        entered.set()
        if mode in ("cancel", "stale_cancel", "bad_control", "ack", "disconnect", "malformed_control"):
            assert release.wait(2)
        if mode in ("ready", "idle"):
            control.wait_ready()
        if mode == "error":
            raise ValueError("💥" * 20000)
        return {"selected": "build", "models": []}

    monkeypatch.setattr(bootstrap, "inspect_configuration", inspect)
    monkeypatch.setattr(runtime, "verify_runtime", lambda config, value: None)
    key, reference = inspection(tmp_path / "documents")
    config = {"reference": "plant.py", "attempt_dir": str(tmp_path)}
    result = []
    thread = threading.Thread(target=lambda: result.append(child.serve(config, right)))
    thread.start()
    try:
        channel.send("hello", {})
        assert channel.receive(2).type == "hello"
        kind = "run" if mode == "unsupported" else "cancel" if mode == "bad_initial" else "inspect"
        body = {"timeout": 1e-100} if mode == "deadline" else {"timeout": "bad"} if mode == "bad_timeout" else {}
        channel.send(kind, {"inspection_ref": reference, **body}, key=key)
        if mode in ("cancel", "stale_cancel", "ready", "bad_control", "ack", "disconnect", "malformed_control", "idle"):
            assert entered.wait(1)
            control_key = key if mode != "stale_cancel" else AttemptKey("c" * 64, "d" * 32, 2)
            if mode == "malformed_control":
                control_key = None
            if mode == "idle":
                assert not control.ready.wait(0.15)
            if mode == "disconnect":
                left.shutdown(socket.SHUT_RDWR)
                assert control.cancelled.wait(1)
                release.set()
                thread.join(2)
                assert result == [2]
                return
            command_kind = (
                "ready_ack"
                if mode in ("ready", "idle")
                else "progress"
                if mode == "bad_control"
                else "ack"
                if mode == "ack"
                else "cancel"
            )
            channel.send(command_kind, {}, key=control_key)
            channel.drain(1)
            if mode in ("cancel", "bad_control", "malformed_control"):
                assert control.cancelled.wait(1)
            if mode in ("stale_cancel", "ack"):
                channel.send("ready_ack", {}, key=key)
                assert control.ready.wait(1)
                assert not control.cancelled.is_set()
            release.set()
        message, _ = terminal(channel, key)
        assert message.type == {
            "cancel": "cancelled",
            "error": "error",
            "unsupported": "error",
            "bad_control": "error",
            "deadline": "error",
            "bad_timeout": "error",
            "bad_initial": "error",
            "malformed_control": "error",
        }.get(mode, "model_info")
        if message.type == "error":
            traceback_text = message.body["traceback"]
            assert isinstance(traceback_text, str)
            assert len(traceback_text.encode("utf-8")) <= 65536
        assert message.envelope["attempt_id"] == key.attempt_id
        thread.join(2)
        assert result == [0 if message.type == "model_info" else 2]
    finally:
        release.set()
        control.cancel()
        thread.join(2)
        channel.close()
        stream.close()
        left.close()


@pytest.mark.parametrize("failure", [None, "cancel", "bad_ack", "disk_full"])
def test_private_run_transfers_metadata_with_ack_and_terminal_cleanup(tmp_path, monkeypatch, failure):
    from dataclasses import asdict
    import errno
    from simulatte.execution.receipts import FragmentReceipt

    def execute(config, request, key, control, spool, send):
        control.phase = "finalizing"
        if failure == "disk_full":
            raise OSError(errno.ENOSPC, "full")
        return driver.metadata_segment(spool, "result-proposal", {"padding": "x" * ((1 << 20) + 9)})

    monkeypatch.setattr(driver, "execute", execute)
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    results = []
    thread = threading.Thread(target=lambda: results.append(child.serve({"attempt_dir": str(tmp_path)}, right)))
    thread.start()
    key = AttemptKey("a" * 64, "b" * 32, 1)
    try:
        channel.send("hello", {})
        assert channel.receive(2).type == "hello"
        channel.send("run", {"request_ref": write_document(tmp_path / "documents", "request", {})}, key=key)
        transferred = 0
        while True:
            message = channel.receive(3)
            if message.type != "artifact_fragment":
                break
            transferred += len(message.payload)
            if failure == "cancel":
                channel.send("cancel", {}, key=key)
            elif failure == "bad_ack":
                channel.send("ack", {}, key=key)
            else:
                segment = _plain(message.body["segment"])
                offset = _plain(message.body["fragment_offset"])
                receipt = FragmentReceipt(
                    segment["id"],
                    offset,
                    len(message.payload),
                    segment["sha256"],
                    offset + len(message.payload) == segment["length"],
                )
                channel.send("ack", asdict(receipt), key=key)
        assert message.type == ("result" if failure is None else "cancelled" if failure == "cancel" else "error")
        if failure == "disk_full":
            assert message.body["code"] == "disk_full"
            assert message.body["phase"] == "finalizing"
        if failure is None:
            assert transferred > 1 << 20
            assert not list((tmp_path / "spool").glob("*.segment"))
        thread.join(3)
        assert results == [0 if failure is None else 2]
    finally:
        try:
            left.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        channel.close()
        stream.close()
        left.close()
        thread.join(3)


def test_inspection_metadata_larger_than_control_frame_uses_durable_fragments(tmp_path, monkeypatch):
    from dataclasses import asdict
    from simulatte.execution.receipts import SegmentReceiver
    from simulatte.execution.store import RunStore
    from simulatte._wire import unpack

    metadata = {"selected": "build", "models": [{"description": "x" * (2 << 20)}]}
    monkeypatch.setattr(bootstrap, "inspect_configuration", lambda config: metadata)
    monkeypatch.setattr(runtime, "verify_runtime", lambda config, value: None)
    _, reference = inspection(tmp_path / "documents")
    config = {"reference": "plant.py", "attempt_dir": str(tmp_path)}
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    results = []
    thread = threading.Thread(target=lambda: results.append(child.serve(config, right)))
    thread.start()
    with RunStore.open(tmp_path / "store") as store:
        requested = InspectionRequest.from_dict(read_document(reference, "request"))
        key = store.assign_inspection(requested, store.create_revision({}))
        store.transition(key, "preparing")
        receiver = SegmentReceiver(store, key)
        try:
            channel.send("hello", {})
            assert channel.receive(2).type == "hello"
            channel.send("inspect", {"inspection_ref": reference}, key=key)
            while True:
                message = channel.receive(3)
                if message.type != "artifact_fragment":
                    break
                receipt = receiver.receive(
                    _plain(message.body["segment"]), _plain(message.body["fragment_offset"]), message.payload
                )
                channel.send("ack", asdict(receipt), key=key)
            assert message.type == "model_info", message.body
            reference = _plain(message.body["metadata_ref"])
            assert _plain(unpack(receiver.segment_path(reference["id"]).read_bytes())) == metadata
            thread.join(3)
            assert results == [0]
            store.complete_inspection(key, reference)
        finally:
            try:
                left.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            channel.close()
            stream.close()
            left.close()
            thread.join(3)


@pytest.mark.parametrize("mismatch", [None, "identity", "reference"])
def test_inspection_reference_is_bound_to_assignment_and_runtime(tmp_path, monkeypatch, mismatch):
    key, reference = inspection(tmp_path / "documents", "plant.py:build")
    if mismatch == "identity":
        key = AttemptKey("b" * 64, key.attempt_id, 1)
    checked = []
    monkeypatch.setattr(runtime, "verify_runtime", lambda config, value: checked.append(value))
    monkeypatch.setattr(bootstrap, "inspect_configuration", lambda config: {"selected": "build", "models": []})
    config = {"reference": "other.py" if mismatch == "reference" else "plant.py:build", "attempt_dir": str(tmp_path)}
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    results = []
    thread = threading.Thread(target=lambda: results.append(child.serve(config, right)))
    thread.start()
    try:
        channel.send("hello", {})
        assert channel.receive(2).type == "hello"
        channel.send("inspect", {"inspection_ref": reference}, key=key)
        message, _ = terminal(channel, key)
        assert message.type == ("model_info" if mismatch is None else "error")
        assert len(checked) == (2 if mismatch is None else 0)
        thread.join(2)
        assert results == [0 if mismatch is None else 2]
    finally:
        try:
            left.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        channel.close()
        stream.close()
        left.close()
        thread.join(2)


def test_child_returns_only_after_its_control_reader_has_ended(tmp_path, monkeypatch):
    # The reader acknowledges fragments with HMAC (OpenSSL). On PyPy a thread that has used OpenSSL and ends while
    # the process exits races OpenSSL's atexit cleanup and the child dies of SIGABRT or SIGSEGV (issue #73), so the
    # child must not return while the reader it stopped is still ending. The delay widens the reader's own exit.
    import time
    from types import SimpleNamespace

    started = []

    def thread(*, target, daemon):
        def slow_end():
            try:
                target()
            finally:
                time.sleep(0.3)

        started.append(threading.Thread(target=slow_end, daemon=daemon))
        return started[-1]

    monkeypatch.setattr(child, "threading", SimpleNamespace(Thread=thread, Event=threading.Event))
    monkeypatch.setattr(bootstrap, "inspect_configuration", lambda config: {"selected": "build", "models": []})
    monkeypatch.setattr(runtime, "verify_runtime", lambda config, value: None)
    key, reference = inspection(tmp_path / "documents")
    config = {"reference": "plant.py", "attempt_dir": str(tmp_path)}
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    results = []
    alive = []

    def serve():
        results.append(child.serve(config, right))
        alive.extend(reader.is_alive() for reader in started)

    server = threading.Thread(target=serve)
    server.start()
    try:
        channel.send("hello", {})
        assert channel.receive(2).type == "hello"
        channel.send("inspect", {"inspection_ref": reference}, key=key)
        assert terminal(channel, key)[0].type == "model_info"
        server.join(5)
        assert results == [0]
        assert alive == [False]
    finally:
        try:
            left.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        channel.close()
        stream.close()
        left.close()
        server.join(5)


@pytest.mark.parametrize("reported", [True, False])
def test_child_error_envelope_of_a_run_failure_carries_kind_instant_and_kpis(tmp_path, monkeypatch, reported):
    from simulatte.failures import Diagnosis, RunFailure

    failure = RunFailure("deadlock", "stuck", Diagnosis(time=30.0, vehicles=("a", "b")))

    def execute(config, request, key, control, spool, send):
        control.phase = "running"
        if reported:
            control.failure_report = {"time": 31.0, "kpis": {"cell/ticks": 3.0}}
        raise failure

    monkeypatch.setattr(driver, "execute", execute)
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    results = []
    thread = threading.Thread(target=lambda: results.append(child.serve({"attempt_dir": str(tmp_path)}, right)))
    thread.start()
    key = AttemptKey("a" * 64, "b" * 32, 1)
    try:
        channel.send("hello", {})
        assert channel.receive(2).type == "hello"
        channel.send("run", {"request_ref": write_document(tmp_path / "documents", "request", {})}, key=key)
        message = channel.receive(3)
        assert message.type == "error"
        body = _plain(message.body)
        assert (body["code"], body["phase"], body["message"]) == ("run_failure", "running", "deadlock: stuck")
        assert body["failure"] == {
            "kind": "deadlock",
            "diagnosis": failure.diagnosis.to_dict(),
            "time": 31.0 if reported else 30.0,  # the driver's instant, else the diagnosis's
            "kpis": {"cell/ticks": 3.0} if reported else None,  # unknown without the driver's record
        }
        thread.join(3)
        assert results == [2]
    finally:
        channel.close()
        stream.close()
        left.close()
        thread.join(3)


def test_child_error_envelope_of_another_exception_has_no_failure(tmp_path, monkeypatch):
    def execute(config, request, key, control, spool, send):
        raise ValueError("model error")

    monkeypatch.setattr(driver, "execute", execute)
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = FramedChannel(stream, stream)
    thread = threading.Thread(target=lambda: child.serve({"attempt_dir": str(tmp_path)}, right))
    thread.start()
    key = AttemptKey("a" * 64, "b" * 32, 1)
    try:
        channel.send("hello", {})
        assert channel.receive(2).type == "hello"
        channel.send("run", {"request_ref": write_document(tmp_path / "documents", "request", {})}, key=key)
        body = _plain(channel.receive(3).body)
        assert body["code"] == "child_error" and "failure" not in body
    finally:
        channel.close()
        stream.close()
        left.close()
        thread.join(3)
