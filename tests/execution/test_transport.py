"""Bounded framing transport keeps diagnostics out of its private channels."""

from __future__ import annotations

import socket
import time

import pytest

from simulatte.execution import transport as m


def test_bidirectional_channel_frames_and_shutdown():
    left, right = socket.socketpair()
    a_io, b_io = left.makefile("rwb", buffering=0), right.makefile("rwb", buffering=0)
    a, b = m.FramedChannel(a_io, a_io), m.FramedChannel(b_io, b_io)
    try:
        a.send("hello", {"side": "a"})
        b.send("hello", {"side": "b"})
        assert a.receive(1).body["side"] == "b"
        assert b.receive(1).body["side"] == "a"
        a.send("artifact_fragment", {"payload_bytes": 3}, payload=b"abc")
        assert b.receive(1).payload == b"abc"
        b.send("cancel", {})
        assert a.receive(1).type == "cancel"
        with pytest.raises(TimeoutError):
            a.receive(0.01)
    finally:
        left.shutdown(socket.SHUT_RDWR)
        a.close()
        b.close()
        a_io.close()
        b_io.close()
        left.close()
        right.close()


def test_outbound_queue_is_bounded_without_a_reader():
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = m.FramedChannel(stream, stream)
    try:
        channel.send("hello", {})
        with pytest.raises(BufferError):
            for _ in range(64):
                channel.send("artifact_fragment", {"payload_bytes": 1 << 20}, payload=b"x" * (1 << 20))
        assert sum(channel._sizes) <= (20 << 20)
        # The data budget cannot consume the reserved control slots.
        channel.send("cancel", {})
    finally:
        left.shutdown(socket.SHUT_RDWR)
        channel.close()
        stream.close()
        left.close()
        right.close()


def test_inbound_flood_fails_with_bounded_storage():
    import time

    from simulatte.execution.protocol import MAGIC, encode_message
    from simulatte.execution.transport import envelope

    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = m.FramedChannel(stream, stream)
    try:
        raw = MAGIC + b"".join(
            encode_message(envelope("hello" if i == 0 else "heartbeat", {}, i, None)) for i in range(140)
        )
        right.sendall(raw)
        deadline = time.monotonic() + 1
        while channel._error is None and time.monotonic() < deadline:
            time.sleep(0.001)
        assert isinstance(channel._error, BufferError)
        assert len(channel._incoming) <= 128
        for _ in range(len(channel._incoming)):
            channel.receive(0.01)
        with pytest.raises(OSError):
            channel.receive(0.01)
    finally:
        left.shutdown(socket.SHUT_RDWR)
        channel.close()
        stream.close()
        left.close()
        right.close()


def test_control_queue_and_drain_deadline_stay_bounded():
    left, right = socket.socketpair()
    stream = left.makefile("rwb", buffering=0)
    channel = m.FramedChannel(stream, stream)
    try:
        channel.send("hello", {})
        # Freeze the writer's dequeue step while checking admission limits.
        # A fast writer can otherwise drain small control frames into the socket
        # before a data frame fills the kernel buffer, making this assertion race.
        with channel._condition:
            with pytest.raises(BufferError):
                for _ in range(64):
                    channel.send("artifact_fragment", {"payload_bytes": 1 << 20}, payload=b"x" * (1 << 20))
            with pytest.raises(BufferError):
                for _ in range(80):
                    channel.send("heartbeat", {})
        with pytest.raises(TimeoutError):
            channel.drain(0.01)
    finally:
        left.shutdown(socket.SHUT_RDWR)
        channel.close()
        stream.close()
        left.close()
        right.close()
    with pytest.raises(OSError):
        channel.send("cancel", {})
    with pytest.raises(OSError):
        channel.drain(0.01)


def test_writer_refuses_zero_progress():
    from types import SimpleNamespace

    channel = object.__new__(m.FramedChannel)
    channel.writer = SimpleNamespace(write=lambda _: 0)
    with pytest.raises(OSError, match="progress"):
        channel._write_all(b"frame")


def test_local_heartbeat_deadline_caps_receive_wait(monkeypatch):
    from types import SimpleNamespace

    clock = [4.0]
    monkeypatch.setattr(m.time, "monotonic", lambda: clock[0])
    transport = object.__new__(m.LocalTransport)
    transport.channel = SimpleNamespace(handshake_complete=True, last_heartbeat=0, receive=lambda timeout: timeout)
    assert transport.receive(20) == 1
    clock[0] = 5
    with pytest.raises(TimeoutError, match="heartbeat"):
        transport.receive(20)


def test_failed_worker_start_preserves_bounded_stderr(tmp_path, monkeypatch):
    from simulatte.execution.diagnostics import Diagnostics

    append = Diagnostics.append

    def late(*args):  # stderr is read after the end of stdout has been seen.
        time.sleep(1.5)
        append(*args)

    monkeypatch.setattr(Diagnostics, "append", late)
    transport = m.LocalTransport.start(tmp_path)
    try:
        with pytest.raises(OSError, match="ModuleNotFoundError"):
            transport.receive(2)
    finally:
        transport.close()
    transport.close()
    assert b"ModuleNotFoundError" in transport.diagnostics.tail("stderr")


def test_a_process_that_outlives_the_worker_does_not_hold_back_its_failure(monkeypatch):
    import os
    import signal
    import subprocess
    import sys

    monkeypatch.setattr(m, "STDERR_TIMEOUT", 1)
    code = (
        "import subprocess, sys\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],"
        " stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)\n"
        "print('left', child.pid, file=sys.stderr)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    transport = m.LocalTransport(process, m.FramedChannel(process.stdout, process.stdin))
    try:
        with pytest.raises(OSError, match=r"left \d+") as caught:
            transport.receive(10)
        assert process.poll() == 0 and transport._errors.is_alive()  # stderr is still open.
        os.kill(int(str(caught.value).split()[-1]), signal.SIGTERM)
    finally:
        transport.close()


def test_close_tolerates_worker_surviving_kill():
    import subprocess
    from types import SimpleNamespace

    transport = object.__new__(m.LocalTransport)
    calls = []

    def wait(timeout):
        calls.append(timeout)
        raise subprocess.TimeoutExpired("worker", timeout)

    closed = []
    transport.channel = SimpleNamespace(
        send=lambda *a: None, drain=lambda t: None, close=lambda: closed.append("channel")
    )
    stream = SimpleNamespace(close=lambda: None)
    transport.process = SimpleNamespace(
        stdin=stream, stdout=stream, stderr=stream, wait=wait, kill=lambda: calls.append("kill")
    )
    transport._errors = SimpleNamespace(join=lambda timeout: None)
    transport._closed = False
    transport.close()
    assert calls == [5, "kill", 5] and closed == ["channel"] and transport._closed
