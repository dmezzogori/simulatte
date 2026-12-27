"""The local viewer capability boundary and byte-range contract."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

pytest.importorskip("starlette")
from starlette.testclient import TestClient

from simulatte.cli import main
from simulatte.studio.server import ViewerServer


@pytest.fixture
def viewer(tmp_path):
    trace = tmp_path / "recording.simtrace"
    trace.write_bytes(b"0123456789")
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("viewer")
    (static / "manifest.json").write_text(json.dumps({"assets": {"index.html": "unused"}}))
    server = ViewerServer(trace, 8123, static)
    with TestClient(server.app, base_url=server.origin) as client:
        yield server, client
    server.close()


def authenticate(server, client):
    link = server.link()
    response = client.get(link)
    assert response.status_code == 200
    assert "location.replace" in response.text
    assert "sessionStorage.getItem" in response.text
    assert "nonce-" in response.headers["content-security-policy"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
    assert client.get(link).status_code == 403
    return {"X-Simulatte-Session": server.secret}


def test_server_capability_and_ranges(viewer):
    server, client = viewer
    assert client.get("/").text == "viewer"
    assert client.head("/").content == b""
    assert client.get("/trace").status_code == 403
    headers = authenticate(server, client)
    assert client.get("/trace").status_code == 403  # Cookie alone never grants access.
    for origin in ["http://attacker.invalid", "null", "http://127.0.0.1:8124"]:
        assert client.get("/trace", headers={**headers, "Origin": origin}).status_code == 403
    for host in ["localhost:8123", "attacker.invalid:8123", "127.0.0.1", "127.0.0.1:8124"]:
        assert client.get("/trace", headers={**headers, "Host": host}).status_code == 403
    full = client.get("/trace", headers={**headers, "Origin": server.origin})
    assert full.content == b"0123456789"
    assert "access-control-allow-origin" not in full.headers
    assert full.headers["cache-control"] == "no-store"
    head = client.head("/trace", headers=headers)
    assert head.headers["content-length"] == "10" and head.content == b""
    for value, expected, content_range in [
        ("bytes=2-4", b"234", "2-4"),
        ("bytes=7-", b"789", "7-9"),
        ("bytes=-2", b"89", "8-9"),
        ("bytes=8-99", b"89", "8-9"),
    ]:
        response = client.get("/trace", headers={**headers, "Range": value, "If-Match": head.headers["etag"]})
        assert response.status_code == 206 and response.content == expected
        assert response.headers["content-range"] == f"bytes {content_range}/10"
    assert client.get("/trace", headers={**headers, "If-Match": '"other"'}).status_code == 412
    for value in [
        "bytes=10-",
        "bytes=4-2",
        "bytes=-0",
        "bytes=1-2,4-5",
        "other=1-2",
        "bytes=a-b",
        "bytes=--",
        "bytes=-",
    ]:
        assert client.get("/trace", headers={**headers, "Range": value}).status_code == 416
    assert client.head("/trace", headers={**headers, "Range": "bytes=1-2"}).status_code == 206
    for path in ["/unknown", "/%2e%2e/secret", "/trace?path=other", "/manifest.json"]:
        assert client.get(path, headers=headers).status_code == 404
    assert client.post("/trace", headers=headers).status_code == 405


def test_links_renewal_head_and_instances(viewer):
    server, client = viewer
    old = server.link()
    new = server.link()
    assert client.get(old).status_code == 403
    assert client.head(new).status_code == 403
    assert client.get(new).status_code == 200
    client.cookies.clear()
    assert client.get("/trace", headers={"X-Simulatte-Session": server.secret}).status_code == 403


@pytest.mark.parametrize("change", ["write", "write_same_size", "replace", "delete", "symlink"])
def test_changed_trace_rejected(viewer, change):
    import os

    server, client = viewer
    headers = authenticate(server, client)
    if change == "write":
        server.path.write_bytes(b"modified")
    elif change == "write_same_size":
        server.path.write_bytes(b"abcdefghij")
        os.utime(server.path, ns=(server.path.stat().st_atime_ns, server.identity.st_mtime_ns))
    else:
        try:
            server.path.unlink()
        except PermissionError as error:
            # Windows denies deletion while the viewer pins the file handle.
            # The rejected mutation must leave the original recording readable.
            if os.name != "nt" or error.winerror != 32:
                raise
            assert server.path.read_bytes() == b"0123456789"
            response = client.get("/trace", headers=headers)
            assert response.status_code == 200 and response.content == b"0123456789"
            return
        if change == "replace":
            server.path.write_bytes(b"0123456789")
        elif change == "symlink":
            server.path.symlink_to(server.static / "index.html")
    assert client.get("/trace", headers=headers).status_code == 409


def test_reject_invalid_trace(viewer, tmp_path):
    server, _ = viewer
    link = tmp_path / "link"
    link.symlink_to(server.path)
    for path in [link, tmp_path / "missing", tmp_path]:
        with pytest.raises(ValueError, match="regular file"):
            ViewerServer(path, 8124, server.static)


def test_cli_help_and_errors(capsys):
    with pytest.raises(SystemExit) as error:
        main(["--help"])
    assert error.value.code == 0
    for port in ["-1", "65536"]:
        with pytest.raises(SystemExit):
            main(["view", "run.simtrace", "--port", port])
    with patch("simulatte.studio.server.serve") as serve:
        assert main(["view", "run.simtrace", "--no-browser"]) == 0
        serve.assert_called_once_with("run.simtrace", port=0, no_browser=True)
        serve.side_effect = ValueError("Readable file required")
        assert main(["view", "run.simtrace"]) == 2
    assert "Readable file required" in capsys.readouterr().err


def test_assets_missing_stale_and_valid(tmp_path, monkeypatch):
    import hashlib
    from importlib.metadata import version

    from simulatte.studio import server

    root = tmp_path
    directory = root / "src/simulatte/studio/static"
    directory.mkdir(parents=True)
    monkeypatch.setattr(server, "__file__", str(directory.parent / "server.py"))
    with pytest.raises(RuntimeError, match="Studio assets"):
        server.assets()
    asset = directory / "index.html"
    asset.write_bytes(b"viewer")
    manifest = {"version": version("simulatte"), "assets": {"index.html": hashlib.sha256(b"viewer").hexdigest()}}

    def publish():
        (directory / "manifest.json").write_text(json.dumps(manifest))

    publish()
    assert server.assets() == directory
    asset.write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="Studio assets"):
        server.assets()
    asset.write_bytes(b"viewer")
    manifest["version"] = "other"
    publish()
    with pytest.raises(RuntimeError, match="Studio assets"):
        server.assets()
    manifest["version"] = version("simulatte")
    frontend = root / "studio"
    frontend.mkdir()
    (frontend / "source.ts").write_bytes(b"source")
    schema = root / "src/simulatte/layout/schema/layout-v1.schema.json"
    schema.parent.mkdir(parents=True)
    schema.write_bytes(b"schema")
    digest = hashlib.sha256()
    digest.update(b"src/simulatte/layout/schema/layout-v1.schema.json\0" + hashlib.sha256(b"schema").digest())
    digest.update(b"studio/source.ts\0" + hashlib.sha256(b"source").digest())
    manifest["source_fingerprint"] = digest.hexdigest()
    publish()
    assert server.assets() == directory
    # Dependency caches, output, and directories are not frontend source inputs.
    for name in ("node_modules", "dist"):
        ignored = frontend / name
        ignored.mkdir()
        (ignored / "generated.js").write_bytes(b"not a source input")
    assert server.assets() == directory
    schema.write_bytes(b"changed schema")
    with pytest.raises(RuntimeError, match="Studio assets"):
        server.assets()
    schema.write_bytes(b"schema")
    (frontend / "source.ts").write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="Studio assets"):
        server.assets()


@pytest.mark.parametrize("no_browser,opened,tty", [(True, False, False), (False, False, False), (False, True, True)])
def test_serve_lifetime(viewer, monkeypatch, capsys, no_browser, opened, tty):
    import io

    from simulatte.studio import server

    existing, _ = viewer
    monkeypatch.setattr(server, "assets", lambda: existing.static)
    monkeypatch.setattr(server.webbrowser, "open", lambda _: opened)

    class Input(io.StringIO):
        def isatty(self):
            return tty

    monkeypatch.setattr(server.sys, "stdin", Input("ignored\nlink\n"))

    class Thread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(server.threading, "Thread", Thread)
    calls = []
    monkeypatch.setattr(server.uvicorn, "Config", lambda app, **kw: (app, kw))

    class Runner:
        def __init__(self, config):
            self.config = config

        def run(self, *, sockets):
            assert sockets[0].getsockname()[0] == "127.0.0.1"
            calls.append(self.config)

    monkeypatch.setattr(server.uvicorn, "Server", Runner)
    server.serve(str(existing.path), no_browser=no_browser)
    assert calls[0][1]["access_log"] is calls[0][1]["proxy_headers"] is False
    output = capsys.readouterr().out
    assert "Ctrl-C" in output
    assert ("/bootstrap?token=" in output) == (no_browser or tty)


def test_view_prints_its_link_at_once_when_stdout_is_a_pipe(tmp_path):
    import os
    import queue
    import subprocess
    import sys
    import threading
    import time

    trace = tmp_path / "recording.simtrace"
    trace.write_bytes(b"0123456789")
    # The built assets are git-ignored and no test lane builds them: the child serves a static directory of its own.
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("viewer")
    (static / "manifest.json").write_text(json.dumps({"assets": {"index.html": "unused"}}))
    child = (
        "import sys\n"
        "from pathlib import Path\n"
        "from unittest.mock import patch\n"
        "from simulatte.studio import server\n"
        "with patch.object(server, 'assets', lambda: Path(sys.argv[2])):\n"
        "    server.serve(sys.argv[1], no_browser=True)\n"
    )
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONUNBUFFERED"}
    errors = tmp_path / "stderr.txt"
    with errors.open("w") as stderr:
        process = subprocess.Popen(
            [sys.executable, "-c", child, str(trace), str(static)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=stderr,
            text=True,
            env=environment,
        )
    lines: queue.Queue[str | None] = queue.Queue()

    def read():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)  # The child closed its output: it has exited.

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    deadline = time.monotonic() + 20

    def next_line() -> str:
        try:
            line = lines.get(timeout=max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            pytest.fail("the viewer printed nothing within 20 s while serving: its output is not flushed")
        if line is None:
            pytest.fail(f"the viewer exited with {process.wait()}: {errors.read_text()}")
        return line

    try:
        # The viewer is still serving when its lines arrive: they are flushed, not left for its exit.
        origin = next_line()
        assert origin.startswith("Simulatte viewer: http://127.0.0.1:")
        assert "Ctrl-C" in next_line()
        assert "/bootstrap?token=" in next_line()
        assert process.poll() is None
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        reader.join(timeout=5)
        process.stdout.close()


def test_fifo_and_portable_read(viewer, tmp_path, monkeypatch):
    import os

    server, client = viewer
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "fifo"
        os.mkfifo(fifo)
        with pytest.raises(ValueError, match="regular file"):
            ViewerServer(fifo, 8124, server.static)
    monkeypatch.delattr(os, "pread", raising=False)
    headers = authenticate(server, client)
    assert client.get("/trace", headers={**headers, "Range": "bytes=2-4"}).content == b"234"


@pytest.mark.parametrize("windows_ctime", [False, True])
def test_portable_binary_ranges(viewer, tmp_path, monkeypatch, windows_ctime):
    import os
    from types import SimpleNamespace

    from simulatte.execution import references

    server, _ = viewer
    trace = tmp_path / "binary.simtrace"
    data = b"ab\r\n\x1a\xffcd"
    trace.write_bytes(data)
    monkeypatch.delattr(os, "pread", raising=False)
    if windows_ctime:
        fstat = os.fstat

        def descriptor_stat(fd):
            value = fstat(fd)
            return SimpleNamespace(
                **{name: getattr(value, name) for name in ("st_mode", "st_dev", "st_ino", "st_size", "st_mtime_ns")},
                st_birthtime_ns=getattr(value, "st_birthtime_ns", value.st_ctime_ns),
                st_ctime_ns=value.st_ctime_ns + 1,
            )

        # CPython's Windows path stat reports creation time as ctime, whereas
        # descriptor stat can report change time. Birth time agrees on both.
        monkeypatch.setattr(references, "_WINDOWS", True)
        monkeypatch.setattr(os, "fstat", descriptor_stat)
    binary = ViewerServer(trace, 8125, server.static)
    try:
        with TestClient(binary.app, base_url=binary.origin) as client:
            headers = authenticate(binary, client)
            assert client.get("/trace", headers=headers).content == data
            assert client.get("/trace", headers={**headers, "Range": "bytes=2-6"}).content == data[2:7]
    finally:
        binary.close()


def test_trace_replacement_during_open_closes_rejected_descriptor(viewer, tmp_path, monkeypatch):
    import os

    server, _ = viewer
    trace = tmp_path / "racy.simtrace"
    replacement = tmp_path / "replacement.simtrace"
    trace.write_bytes(b"original")
    replacement.write_bytes(b"replacement")
    opened = []
    original_open = os.open

    def replace_before_open(path, flags):
        replacement.replace(trace)
        descriptor = original_open(path, flags)
        opened.append(descriptor)
        return descriptor

    monkeypatch.setattr(os, "open", replace_before_open)
    with pytest.raises(ValueError, match="regular file"):
        ViewerServer(trace, 8124, server.static)
    assert len(opened) == 1
    with pytest.raises(OSError):
        os.fstat(opened[0])


@pytest.mark.parametrize("stage", ["before_read", "after_read", "short_read"])
def test_stream_rejects_changes_after_response_headers(viewer, monkeypatch, stage):
    import os

    server, client = viewer
    headers = authenticate(server, client)
    checks = iter([True, False] if stage == "before_read" else [True, True, False])
    monkeypatch.setattr(server, "unchanged", lambda: next(checks))
    if stage == "short_read":
        monkeypatch.setattr(os, "pread", lambda *args: b"", raising=False)
    with pytest.raises(RuntimeError, match="Recording changed; reopen the trace"):
        client.get("/trace", headers=headers)
    # A failed response does not own or close the server's shared descriptor.
    assert os.fstat(server.fd).st_size == 10


def test_allowlisted_asset_symlink_cannot_escape_static_directory(viewer, tmp_path):
    server, client = viewer
    outside = tmp_path / "private.txt"
    outside.write_text("private recording contents")
    (server.static / "escape.js").symlink_to(outside)
    server.allowed.add("escape.js")
    response = client.get("/escape.js")
    assert response.status_code == 404
    assert "private recording contents" not in response.text


def test_duplicate_origin_and_credentials_are_rejected(viewer):
    server, client = viewer
    headers = authenticate(server, client)
    for duplicates in [
        [("Origin", server.origin), ("Origin", "http://attacker.invalid")],
        [("X-Simulatte-Session", server.secret), ("X-Simulatte-Session", "other")],
    ]:
        pairs = list(headers.items()) if duplicates[0][0] == "Origin" else []
        assert client.get("/trace", headers=pairs + duplicates).status_code == 403
