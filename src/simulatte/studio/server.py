"""A loopback-only capability server for one immutable recorded file."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import socket
import stat
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn
from starlette.applications import Starlette

from simulatte.execution.references import _identity
from simulatte.studio.auth import LocalServer

BUILD_COMMAND = "pnpm --dir studio build && uv run python studio/scripts/package_assets.py"


def assets() -> Path:
    directory = Path(__file__).with_name("static")
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        from importlib.metadata import version

        if manifest["version"] != version("simulatte"):
            raise ValueError("version")
        for name, digest in manifest["assets"].items():
            path = directory / name
            if (
                not path.resolve().is_relative_to(directory.resolve())
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest
            ):
                raise ValueError("hash")
        # Editable checkout: check source freshness using the standalone build hook without importing hatchling.
        root = directory.parents[3]
        if (root / "studio").is_dir():
            digest = hashlib.sha256()
            excluded = {"node_modules", "dist", "test-results", "playwright-report", ".vite", ".build"}
            # The JSON schemas the frontend imports, as hatch_build.SCHEMAS and studio/scripts/stamp.mjs list them.
            schemas = ("layout/schema/layout-v1.schema.json", "experiments/schema/experiment-v1.schema.json")
            inputs = [*(root / "src/simulatte" / name for name in schemas), *(root / "studio").rglob("*")]
            for path in sorted(inputs, key=lambda p: p.as_posix()):
                relative = path.relative_to(root)
                if path.is_file() and not excluded.intersection(relative.parts):
                    digest.update(relative.as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
            if digest.hexdigest() != manifest["source_fingerprint"]:
                raise ValueError("source")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f"Studio assets missing or stale. Run {BUILD_COMMAND}") from error
    return directory


class ViewerServer(LocalServer):
    def __init__(self, trace: Path, port: int, static: Path):
        self.path = trace.absolute()
        try:
            before = self.path.lstat()
            if not stat.S_ISREG(before.st_mode):
                raise OSError("Not a regular file")
            self.fd = os.open(
                self.path,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0),
            )
        except OSError as error:
            raise ValueError("Trace must be a readable regular file, not a symlink") from error
        self.identity = os.fstat(self.fd)
        if not stat.S_ISREG(self.identity.st_mode) or (before.st_dev, before.st_ino) != (
            self.identity.st_dev,
            self.identity.st_ino,
        ):
            os.close(self.fd)
            raise ValueError("Trace must be a readable regular file")
        super().__init__(port, static, mode="view")
        self.etag = '"' + secrets.token_hex(32) + '"'
        self.app = Starlette(
            routes=[
                self.route("/bootstrap", self.bootstrap, query=True),
                self.route("/trace", self.trace, locked="Authentication required. Open a fresh terminal link."),
                self.route("/{path:path}", self.asset),
            ]
        )

    def unchanged(self) -> bool:
        try:
            current = os.stat(self.path, follow_symlinks=False)
            opened = os.fstat(self.fd)
            # Compare change time within the descriptor API too: on Windows
            # path stat exposes creation time under ctime, but fstat can detect
            # a same-size rewrite even when the caller restores mtime.
            return (
                _identity(current) == _identity(self.identity) == _identity(opened)
                and opened.st_ctime_ns == self.identity.st_ctime_ns
            )
        except OSError:
            return False

    async def trace(self, request):
        if not self.unchanged():
            return self.refuse("Recording changed. Close the viewer and reopen the trace.", 409)
        if request.headers.get("if-match", self.etag) != self.etag:
            return self.refuse("Recording identity changed", 412)
        # An empty Range header asks for the whole recording, like none.
        raw = request.headers.get("range") or None
        return await self.ranged(request, raw, self.identity.st_size, self.etag, self.chunks)

    def chunks(self, start: int, end: int):
        while start <= end:
            if not self.unchanged():
                raise RuntimeError("Recording changed; reopen the trace")
            size = min(1024 * 1024, end - start + 1)
            if hasattr(os, "pread"):
                data = os.pread(self.fd, size, start)
            else:
                with self.lock:
                    os.lseek(self.fd, start, os.SEEK_SET)
                    data = os.read(self.fd, size)
            if not data or not self.unchanged():
                raise RuntimeError("Recording changed; reopen the trace")
            start += len(data)
            yield data

    def close(self) -> None:
        os.close(self.fd)


def announce(server: LocalServer, name: str, *, no_browser: bool) -> None:
    """Print where ``server`` listens, open its one-time link, and print a new one for each ``link`` typed."""
    print(f"{name}: {server.origin}\nCtrl-C to stop. Enter link for a fresh one-time browser link.", flush=True)
    link = server.link()
    if no_browser:
        print(link, flush=True)
    elif not webbrowser.open(link):
        print("Browser could not open. Enter link below, or restart with --no-browser.", flush=True)

    def terminal():
        for line in sys.stdin:
            if line.strip() == "link":
                print(server.link(), flush=True)

    if sys.stdin.isatty():
        threading.Thread(target=terminal, daemon=True).start()


def server_config(app):
    # The backend is named, since Uvicorn's default can change. This one stops reading from the socket while a message
    # waits for the app, so a client can queue no more than one read of the socket (256 KiB). Access logs must never
    # persist bootstrap credentials.
    return uvicorn.Config(
        app,
        loop="asyncio",
        http="h11",
        ws="websockets-sansio",
        ws_max_size=256 << 10,
        ws_per_message_deflate=False,
        proxy_headers=False,
        access_log=False,
        log_level="critical",
        reload=False,
        workers=1,
    )


def serve(trace: str, *, port: int = 0, no_browser: bool = False) -> None:
    static = assets()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
        sock.listen(128)
        viewer = ViewerServer(Path(trace), sock.getsockname()[1], static)
        try:
            announce(viewer, "Simulatte viewer", no_browser=no_browser)
            # No model modules are imported here.
            uvicorn.Server(server_config(viewer.app)).run(sockets=[sock])
        finally:
            viewer.close()
