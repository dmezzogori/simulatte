"""Real process trees must be reaped even when a descendant holds output open."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time

import pytest

from simulatte.execution import process as m


def alive(pid):
    result = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return bool(result.stdout.strip()) and not result.stdout.strip().startswith("Z")


def gone(*pids):
    deadline = time.monotonic() + 5
    while any(alive(pid) for pid in pids) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not any(alive(pid) for pid in pids)


@pytest.mark.skipif(os.name != "posix", reason="POSIX group/guardian integration")
@pytest.mark.parametrize("parent_exit", [True, False])
def test_ordinary_descendants_reaped_on_exit_or_cancel(tmp_path, parent_exit):
    pid_file = tmp_path / "pids"
    script = (
        "import subprocess,sys,os,time\nfrom pathlib import Path\n"
        'child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"])\n'
        f'Path({str(pid_file) + ".tmp"!r}).write_text(str(os.getpid())+" "+str(child.pid))\n'
        f"Path({str(pid_file) + '.tmp'!r}).replace({str(pid_file)!r})\n"
        + ("sys.exit(0)\n" if parent_exit else "time.sleep(60)\n")
    )
    process = m.ContainedProcess.start([sys.executable, "-I", "-S", "-c", script])
    try:
        deadline = time.monotonic() + 5
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        pids = [int(pid) for pid in pid_file.read_text().split()]
        if not parent_exit:
            process.terminate()
        assert process.wait(timeout=5) == (0 if parent_exit else -signal.SIGTERM)
        # A daemon reader must not hold BufferedReader's lock at interpreter exit.
        # The child exit code alone would hide a guardian SIGABRT and its delay.
        assert process._guardian.returncode == 0
        assert b"Fatal Python error" not in process.stderr.read()
        gone(*pids)
        assert process.stdout.read() == b""
    finally:
        process.close()


@pytest.mark.skipif(os.name != "posix", reason="POSIX group/guardian integration")
def test_group_of_unreaped_descendants_counts_as_gone():
    # The holder starts a descendant in the child's group, then leaves the group and never reaps it. After the
    # terminate the group holds one zombie, and macOS answers a signal to such a group with EPERM, not ESRCH.
    holder = (
        "import os,subprocess,sys,time\n"
        'subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"])\n'
        "os.setpgid(0,0)\nprint(os.getpid(),flush=True)\ntime.sleep(60)\n"
    )
    script = (
        "import subprocess,sys,time\n"
        f'holder=subprocess.Popen([sys.executable,"-c",{holder!r}],stdout=subprocess.PIPE)\n'
        "print(holder.stdout.readline().decode().strip(),flush=True)\ntime.sleep(60)\n"
    )
    process = m.ContainedProcess.start([sys.executable, "-I", "-S", "-c", script])
    holder_pid = None
    try:
        holder_pid = int(process.stdout.readline())
        process.terminate()
        assert process.wait(timeout=5) == -signal.SIGTERM
        assert process._guardian.returncode == 0
    finally:
        try:
            process.close()
        finally:
            if holder_pid is not None:
                os.kill(holder_pid, signal.SIGKILL)


@pytest.mark.skipif(os.name != "posix", reason="POSIX lifeline integration")
def test_supervisor_hard_death_cleans_cpu_bound_child(tmp_path):
    pid_file = tmp_path / "pids"
    script = (
        "import sys,time\nfrom pathlib import Path\n"
        f"sys.path.insert(0,{str(__import__('pathlib').Path(m.__file__).parents[2])!r})\n"
        "from simulatte.execution.process import ContainedProcess\n"
        f'p=ContainedProcess.start([sys.executable,"-I","-S","-c","while True: pass"])\n'
        f"Path({str(pid_file) + '.tmp'!r}).write_text(str(p.pid))\n"
        f"Path({str(pid_file) + '.tmp'!r}).replace({str(pid_file)!r})\n"
        "time.sleep(60)\n"
    )
    supervisor = subprocess.Popen([sys.executable, "-c", script])
    try:
        deadline = time.monotonic() + 5
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        pid = int(pid_file.read_text())
        supervisor.kill()
        supervisor.wait(timeout=5)
        gone(pid)
    finally:
        if supervisor.poll() is None:
            supervisor.kill()
            supervisor.wait()


def test_a_program_that_visits_the_new_port_first_is_not_taken_for_the_guardian(monkeypatch):
    visitors, popen = [], subprocess.Popen

    def visited(args, **options):
        if "--guardian" in args:
            visitors.extend(socket.create_connection(("127.0.0.1", int(args[-1]))) for _ in range(3))
            visitors[0].sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            visitors[1].close()  # and the third says nothing
        return popen(args, **options)

    monkeypatch.setattr(m.subprocess, "Popen", visited)
    process = m.ContainedProcess.start([sys.executable, "-I", "-S", "-c", "print('ran')"])
    try:
        assert process.stdout.read().strip() == b"ran" and process.wait() == 0
        assert visitors[2].recv(1) == b""  # its connection was closed
    finally:
        process.close()
        for visitor in visitors:
            visitor.close()


def test_a_guardian_that_ends_at_once_is_reported_at_once(monkeypatch):
    popen = subprocess.Popen
    monkeypatch.setattr(
        m.subprocess, "Popen", lambda args, **options: popen([sys.executable, "-I", "-S", "-c", ""], **options)
    )
    started = time.monotonic()
    with pytest.raises(OSError):
        m.ContainedProcess.start(["unused"])
    assert time.monotonic() - started < 9


def test_spawn_failure_refuses_execution_and_releases_guardian():
    with pytest.raises(OSError, match="launch"):
        m.ContainedProcess.start(["/sp4/no-such-executable"])


@pytest.mark.skipif(os.name != "posix", reason="POSIX guardian control paths")
@pytest.mark.parametrize(
    ("command", "early"), [(b"T", False), (b"K", False), (b"?", False), (b"", False), (b"K", True)]
)
def test_guardian_control_pipe_and_status_cleanup(command, early):
    import json
    import socket
    import threading

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(5)
    read_fd, write_fd = os.pipe()
    lifeline = os.fdopen(read_fd, "rb")
    writer = os.fdopen(write_fd, "wb", buffering=0)
    outcome = []
    thread = threading.Thread(target=lambda: outcome.append(m._guardian(listener.getsockname()[1], "token", lifeline)))
    thread.start()
    connection, _ = listener.accept()
    stream = connection.makefile("rb")
    try:
        writer.write(
            json.dumps(
                {"argv": [sys.executable, "-I", "-S", "-c", "import time; time.sleep(60)"], "cwd": None}
            ).encode()
            + b"\n"
            + (command if early else b"")
        )
        started = json.loads(stream.readline())
        assert started["type"] == "started"
        if early:
            pass
        elif command:
            writer.write(command)
        else:
            writer.close()
        result = json.loads(stream.readline())
        assert result["code"] == (-signal.SIGTERM if command == b"T" else -signal.SIGKILL)
        thread.join(5)
        assert outcome == [0]
        gone(started["pid"])
    finally:
        writer.close()
        thread.join(5)
        lifeline.close()
        stream.close()
        connection.close()
        listener.close()


@pytest.mark.parametrize(
    "raw",
    [b"bad\n", b"{}", b"x" * (256 * 1024 + 1), b'{"argv":["/no/such/program"],"cwd":null}\n'],
    ids=["invalid-json", "missing-newline", "oversized", "missing-program"],
)
def test_guardian_malformed_configuration_is_reported(raw):
    import io
    import json
    import socket
    import threading

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    result = []
    thread = threading.Thread(
        target=lambda: result.append(m._guardian(listener.getsockname()[1], "token", io.BytesIO(raw)))
    )
    thread.start()
    connection, _ = listener.accept()
    with connection.makefile("rb") as stream:
        assert json.loads(stream.readline())["type"] == "error"
    thread.join(5)
    assert result == [2]
    connection.close()
    listener.close()


@pytest.mark.skipif(os.name != "posix", reason="Guardian failure backup uses POSIX group ids")
def test_guardian_failure_still_cleans_known_child_group():
    process = m.ContainedProcess.start([sys.executable, "-I", "-S", "-c", "import time; time.sleep(60)"])
    process._guardian.kill()
    process._guardian.wait(timeout=5)
    try:
        with pytest.raises(OSError, match="guardian lost"):
            process.close()
        gone(process.pid)
    finally:
        # Bound a failing test too; never leave a process tree behind.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


@pytest.mark.parametrize("raw", [b"[]\n", b"x" * 9000, b""])
def test_guardian_status_parser_refuses_corruption(raw):
    import io
    import socket
    from types import SimpleNamespace

    left, right = socket.socketpair()
    guardian = SimpleNamespace(stdout=io.BytesIO(), stderr=io.BytesIO())
    process = m.ContainedProcess(guardian, left, 123)
    try:
        import threading

        def produce():
            right.sendall(raw)
            right.shutdown(socket.SHUT_WR)

        sender = threading.Thread(target=produce)
        sender.start()
        with pytest.raises((OSError, ValueError)):
            process._receive(0.2)
        sender.join(1)
    finally:
        left.close()
        right.close()


def test_guardian_status_deadline_and_invalid_exit():
    import io
    import socket
    from types import SimpleNamespace

    left, right = socket.socketpair()
    process = m.ContainedProcess(SimpleNamespace(stdout=io.BytesIO(), stderr=io.BytesIO()), left, 123)
    try:
        with pytest.raises(TimeoutError):
            process._receive(0)
        right.sendall(b'{"type":"exit","code":true}\n')
        with pytest.raises(OSError, match="exit status"):
            process.wait(0.2)
    finally:
        left.close()
        right.close()


def test_unsupported_platform_and_missing_guardian_interpreter(monkeypatch):
    from types import SimpleNamespace

    with monkeypatch.context() as patch:
        patch.setattr(m, "os", SimpleNamespace(name="unsupported"))
        with pytest.raises(OSError, match="unavailable"):
            m.ContainedProcess.start(["anything"])
    with monkeypatch.context() as patch:
        patch.setattr(m, "sys", SimpleNamespace(executable="/sp4/no-interpreter"))
        with pytest.raises(OSError):
            m.ContainedProcess.start(["anything"])


def test_oversize_process_configuration_never_launches_user_code():
    with pytest.raises(ValueError, match="limit"):
        m.ContainedProcess.start(["x" * (256 * 1024)])
