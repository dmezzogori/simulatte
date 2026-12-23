"""Shared loopback capability boundary for read-only Viewer and mutable Studio."""

from __future__ import annotations

import asyncio
import hmac
import json
import mimetypes
import secrets
import threading
from pathlib import Path

from starlette.responses import HTMLResponse, Response, StreamingResponse
from starlette.routing import Route

from simulatte.studio.http import parse_range

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def response_headers():
    return {
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": CSP,
    }


class SessionAuth:
    def __init__(self, port: int, *, mode="view"):
        if mode not in ("view", "studio"):
            raise ValueError("Invalid application mode")
        self.mode = mode
        self.origin = f"http://127.0.0.1:{port}"
        self.host = f"127.0.0.1:{port}"
        self.secret = secrets.token_urlsafe(32)
        self.cookie_name = "simulatte-" + secrets.token_hex(8)
        self.cookie = secrets.token_urlsafe(32)
        self.token = ""
        self.lock = threading.Lock()

    def link(self) -> str:
        with self.lock:
            self.token = secrets.token_urlsafe(32)
            return f"{self.origin}/bootstrap?token={self.token}"

    def headers_valid(self, connection, *, require_origin=False):
        hosts = connection.headers.getlist("host")
        origins = connection.headers.getlist("origin")
        return hosts == [self.host] and (origins == [self.origin] or (not origins and not require_origin))

    def cookie_valid(self, connection):
        return hmac.compare_digest(connection.cookies.get(self.cookie_name, "").encode(), self.cookie.encode())

    def authenticated(self, connection, *, secret=None):
        if secret is None:
            values = connection.headers.getlist("x-simulatte-session")
            if len(values) != 1:
                return False
            secret = values[0]
        return (
            type(secret) is str
            and self.cookie_valid(connection)
            and hmac.compare_digest(secret.encode(), self.secret.encode())
        )

    async def bootstrap(self, request):
        headers = response_headers()
        tokens = request.query_params.getlist("token")
        token = tokens[0] if len(tokens) == 1 else ""
        with self.lock:
            accepted = bool(self.token and hmac.compare_digest(token.encode(), self.token.encode()))
            if accepted and request.method == "GET":
                self.token = ""
            else:
                accepted = False
        if not accepted:
            return Response(
                "Link unavailable. Enter link in the serving terminal, or restart with --no-browser.",
                status_code=403,
                headers=headers,
            )
        nonce = secrets.token_urlsafe(24)
        headers["Content-Security-Policy"] = (
            f"default-src 'none'; script-src 'nonce-{nonce}'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )
        body = (
            f'<!doctype html><meta charset="utf-8"><title>Simulatte</title><p id="message">Opening Simulatte…</p>'
            f'<script nonce="{nonce}">try {{const key={json.dumps(self.secret)};'
            'sessionStorage.setItem("simulatte-session",key);'
            f'sessionStorage.setItem("simulatte-mode",{json.dumps(self.mode)});'
            'if(sessionStorage.getItem("simulatte-session")!==key)throw Error();'
            'location.replace("/");}catch{document.getElementById("message").textContent='
            '"Browser storage unavailable. Enable session storage, then enter link in the serving terminal '
            'or restart with --no-browser.";}</script>'
        )
        result = HTMLResponse(body, headers=headers)
        result.set_cookie(self.cookie_name, self.cookie, httponly=True, samesite="strict", path="/")
        return result


class LocalServer(SessionAuth):
    """What the viewer and Studio have in common: the checks before every answer, byte ranges and packaged files."""

    methods = ("GET", "HEAD")

    def __init__(self, port, static, *, mode):
        super().__init__(port, mode=mode)
        self.static = Path(static)
        self.allowed = set(json.loads((self.static / "manifest.json").read_text(encoding="utf-8"))["assets"])

    def refuse(self, message, status, headers=None):
        return Response(message, status_code=status, headers={**response_headers(), **(headers or {})})

    def route(self, path, endpoint, *, methods=("GET", "HEAD"), query=False, locked=None):
        """The route from ``path`` to ``endpoint``, which answers only a request that passes the checks.

        ``locked`` is the refusal of a request without the session secret, for a path that needs it.
        """

        async def checked(request):
            if not self.headers_valid(request, require_origin=request.method == "PUT"):
                return self.refuse("Invalid host or origin", 403)
            if request.url.query and not query:
                return self.refuse("Unknown resource", 404)
            if locked is not None and not self.authenticated(request):
                return self.refuse(locked, 403)
            if request.method not in methods:
                return self.refuse("Unknown resource", 404)
            return await endpoint(request)

        # Every route takes every method of the server: a wrong one passes the same checks as an unknown path.
        return Route(path, checked, methods=self.methods)

    async def asset(self, request):
        """A packaged file that the manifest names."""
        name = request.path_params["path"] or "index.html"
        path = self.static / name
        if (
            name not in self.allowed
            or ".." in Path(name).parts
            or not path.resolve().is_relative_to(self.static.resolve())
        ):
            return self.refuse("Unknown resource", 404)
        data = path.read_bytes()
        return Response(
            data if request.method == "GET" else b"",
            media_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
            headers={**response_headers(), "Content-Length": str(len(data))},
        )

    async def ranged(self, request, raw, length, etag, chunks, *, validate=None):
        """The bytes that the ``Range`` header ``raw`` asks for; ``validate`` checks them before the answer starts."""
        try:
            start, end, status = parse_range(raw, length)
        except ValueError:
            return self.refuse("Invalid range", 416, {"Content-Range": f"bytes */{length}"})
        if validate is not None:
            await asyncio.to_thread(validate, start, end)
        headers = {
            **response_headers(),
            "ETag": etag,
            "Content-Length": str(end - start + 1),
            "Accept-Ranges": "bytes",
            "Content-Type": "application/octet-stream",
        }
        if status == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{length}"
        if request.method == "HEAD":
            return Response(status_code=status, headers=headers)
        return StreamingResponse(chunks(start, end), status_code=status, headers=headers)
