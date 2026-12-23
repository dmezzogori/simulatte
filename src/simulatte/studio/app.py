"""Authenticated local Studio application; user Python runs only in execution children."""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import asdict
from functools import partial

from starlette.applications import Starlette
from starlette.responses import Response, StreamingResponse
from starlette.routing import WebSocketRoute

from simulatte.execution import scheduler
from simulatte.execution.layout_files import backup_layout, read_layout_file, stage_layout
from simulatte.execution.receipts import segment_file
from simulatte.execution.references import read_document
from simulatte.execution.schema import AttemptKey, Revision, _plain
from simulatte.execution.snapshot import non_source_members
from simulatte.execution.store import INTERACTIVE, RevisionConflict, StaleAttempt, _read
from simulatte.layout.io import parse_layout
from simulatte.layout.layers import FileLayer
from simulatte.layout.types import LayoutLimits
from simulatte.studio.auth import LocalServer, response_headers
from simulatte.studio.experiments import ExperimentCommands, prefix, replays, run_summary
from simulatte.studio.http import ImmutableFile, RangeSource, References
from simulatte.studio.lifecycle import ProjectSession
from simulatte.studio.websocket import (
    EXPERIMENT_COMMANDS,
    CommandCache,
    ConnectionHub,
    ProtocolError,
    encode_message,
    json_values,
)

# Attempt events that become the interactive ``run_state``. On other slots they only refresh ``workers_state``:
# ``experiment_progress`` and ``replay_state`` carry replication and replay outcomes.
_RUN_STATES = ("queued", "ready", "result", "cancelled", "failed", "lost", "disk_full", "validation_failed")


def _json(value, status=200, headers=None):
    return Response(
        json.dumps(json_values(value), allow_nan=False),
        status_code=status,
        media_type="application/json",
        headers={**response_headers(), **(headers or {})},
    )


class StudioServer(LocalServer):
    methods = ("GET", "HEAD", "PUT")

    def __init__(self, coordinator, port, static, *, timeout=None, configure=None, watcher=None, workers_error=None):
        super().__init__(port, static, mode="studio")
        self.coordinator = coordinator
        self.timeout = timeout
        self.progress = None
        self._unbound_layout = None
        self.references = References()
        self.session = ProjectSession(coordinator, timeout=timeout, configure=configure, watcher=watcher)
        self.experiments = ExperimentCommands(coordinator, timeout=timeout, workers_error=workers_error)
        self._run_states = {}  # The last announced status of each experiment run.
        self.commands = asyncio.Lock()
        self.http_commands = CommandCache()
        self.hub = ConnectionHub(self, self.command, self.state)
        # A parameter takes the rest of the path: its endpoint, not the router, refuses a wrong address.
        self.app = Starlette(
            routes=[
                WebSocketRoute("/ws", self.hub.handle),
                self.route("/bootstrap", self.bootstrap, query=True),
                self.api("/api/state", self.get_state),
                self.api("/api/references/{identity:path}", self.get_reference),
                self.api("/api/prefix/{address:path}", self.get_prefix),
                self.api("/api/layout", partial(self.put_layout, save=True), methods=("PUT",)),
                self.api("/api/layout/validate", partial(self.put_layout, save=False), methods=("PUT",)),
                self.api("/api/{path:path}", self.unknown),
                self.route("/{path:path}", self.asset),
            ],
            lifespan=self.lifespan,
        )

    @asynccontextmanager
    async def lifespan(self, app):
        watching = asyncio.create_task(self.session.run())
        pumping = asyncio.create_task(self._pump())
        try:
            yield
        finally:
            try:
                self.session.close()
                await self.hub.close()
            finally:
                pumping.cancel()
                try:
                    await asyncio.gather(pumping, watching, return_exceptions=True)
                finally:
                    await asyncio.to_thread(self.coordinator.close)

    def _body(self, value):
        # Leave headroom for the envelope; large authoritative values have HTTP references.
        try:
            if len(encode_message(value)) <= 128 << 10:
                return value
        except ProtocolError:
            pass
        return {"ref": self.references.put(value)}

    def _view(self, view):
        if view is None:
            return None
        return {
            "revision": asdict(view.revision),
            "key": asdict(view.key),
            "committed": view.committed,
            "layout": self.references.put(view.bundle.to_dict()),
        }

    _prefix = staticmethod(prefix)

    def snapshot(self):
        co = self.coordinator
        with co._condition, co.store._mutex:
            inputs = co.inputs.state
            revision = co.store.current_revision()
            metadata = self.session.metadata
            if inputs is not None:
                metadata = co.inputs.captured_inputs()[1].metadata
            with co.store._transaction() as db:
                row = db.execute(
                    "SELECT a.* FROM attempts a JOIN slots s ON s.active=a.id WHERE s.name=?", (INTERACTIVE,)
                ).fetchone()
                active = None
                if row is not None:
                    active = {
                        "key": asdict(AttemptKey(row["request_id"], row["id"], row["generation"])),
                        "revision": row["revision"],
                        "status": row["status"],
                        "details": _read(row["details"]),
                        "prefix": self._prefix(db, row["id"]),
                    }
                results = [
                    {
                        "key": asdict(AttemptKey(item["request_id"], item["id"], item["generation"])),
                        "revision": item["revision"],
                        "origin": {"number": item["revision"], "digest": item["revision_digest"]},
                        "created": item["created"],
                        "trace": self._prefix(db, item["id"]),
                    }
                    for item in db.execute(
                        "SELECT a.*,r.created,v.digest AS revision_digest FROM results r "
                        "JOIN attempts a ON a.id=r.attempt JOIN revisions v ON v.number=a.revision "
                        "WHERE a.slot=? ORDER BY a.generation DESC LIMIT 20",
                        (INTERACTIVE,),
                    ).fetchall()
                ]
                # Experiment replications and replays have their own lists; they never become the interactive view.
                latest = db.execute(
                    "SELECT * FROM attempts WHERE slot=? ORDER BY generation DESC LIMIT 1", (INTERACTIVE,)
                ).fetchone()
                latest_attempt = (
                    None
                    if latest is None
                    else {
                        "key": asdict(AttemptKey(latest["request_id"], latest["id"], latest["generation"])),
                        "revision": latest["revision"],
                        "status": latest["status"],
                        "details": _read(latest["details"]),
                    }
                )
                replay_list = replays(db, self._prefix)
            state = {
                "revision": None if revision is None else asdict(revision),
                "inputs": None
                if inputs is None
                else {"options": _plain(inputs.options), "issues": _plain(inputs.issues)},
                "startup": dict(self.session.status),
                "active": active,
                "results": results,
                "latest_attempt": latest_attempt,
                "progress": self.progress
                if active is not None
                and self.progress is not None
                and self.progress["attempt_id"] == active["key"]["attempt_id"]
                else None,
                "fatal": None if co._fatal is None else {"status": co._fatal.status, "details": co._fatal.details},
                "experiments": scheduler.runs(co.store, limit=20),
                "workers": self.experiments.workers(),
                "replays": replay_list,
            }
            view = co.store.presentation_view(revision=revision) if revision is not None else None
            last_good = co.store.presentation_view(committed_only=True)
        # Outside the locks: listing reads Git membership. Watcher errors are reported on their own.
        try:
            members = non_source_members(co.project)
        except (OSError, ValueError):
            members = ()
        state["experiment_files"] = [name for name in members if name.endswith(".experiment.json")]
        state["model"] = co.project.model
        state["metadata"] = None if metadata is None else self.references.put(metadata)
        state["view"] = self._view(view)
        state["last_good"] = self._view(last_good)
        return state

    async def state(self):
        return self._body(await asyncio.to_thread(self.snapshot))

    def _check_revision(self, raw):
        revision = None if raw is None else Revision(**raw)
        if revision is None or self.coordinator.store.current_revision() != revision:
            raise RevisionConflict("Project revision changed; reload before editing")
        return revision

    def _command(self, message):
        kind, body = message["type"], message["body"]
        co = self.coordinator
        if kind == "state.get":
            return {"ok": True, "state": self.snapshot()}
        if kind == "layout.get":
            with co._condition:
                if co.inputs.state is None:
                    revision = co.store.current_revision()
                    if revision is None or self._unbound_layout is None or self._unbound_layout[0] != revision:
                        self._unbound_layout = (revision, read_layout_file(co.project.root, co.project.layout))
                    captured = self._unbound_layout[1]
                else:
                    state, _, captured = co.inputs.captured_inputs()
                    revision = state.revision
            try:
                layout = {"valid": True, "layer": captured.layer().to_dict(), "sha256": captured.digest}
            except ValueError as error:
                layout = {
                    "valid": False,
                    "raw": (captured.raw or b"").decode("utf-8", errors="replace"),
                    "error": str(error)[:4096],
                }
            return {
                "ok": True,
                "layout": self.references.put(layout),
                "revision": None if revision is None else asdict(revision),
            }
        with co._condition:
            base = self._check_revision(message["revision"])
            if kind == "run.start":
                if body:
                    raise ValueError("run.start takes no execution overrides; use params.set")
                if self.session.status["phase"] == "error":
                    raise ValueError("Review and Apply execution inputs after a startup error")
                state = co.inputs.state
                if state is None or state.revision != base or state.request is None:
                    raise ValueError("Complete valid model inputs before running")
                return {"ok": True, "key": asdict(co.submit(state.request, base, timeout=self.timeout))}
            if kind == "run.cancel":
                if set(body) != {"request_id"}:
                    raise ValueError("Cancel requires the exact execution request and attempt")
                key = AttemptKey(body["request_id"], message.get("attempt_id"), message.get("generation"))
                if not co.cancel(key):
                    raise StaleAttempt("Attempt is no longer active")
                return {"ok": True, "key": asdict(key)}
        if kind == "params.set":
            reviewing = self.session.status["phase"] == "error"
            state = co.inputs.apply(base, body, auto_run=not reviewing, timeout=self.timeout)
            if reviewing:
                co.submit(state.request, state.revision, timeout=self.timeout)
                self.session._status("ready")
            return {"ok": True, "revision": asdict(state.revision)}
        raise ValueError("Unsupported Studio command")

    def _validate_layout(self, revision, layer):
        validation = self.coordinator.inputs.preview_layout(
            self._check_revision(revision), layer, timeout=self.timeout or 30
        )
        return {
            "ok": True,
            "revision": asdict(validation.revision),
            "requires_rerun": validation.requires_rerun,
            "layout": None if validation.bundle is None else self.references.put(validation.bundle.to_dict()),
            "changed_paths": validation.changed_paths,
        }

    def _write_layout(self, revision, layer):
        """Save the layout of the prepared model, or replace the invalid file that stopped its inspection."""
        co = self.coordinator
        if co.inputs.state is not None:
            state = co.inputs.write_layout(self._check_revision(revision), layer, timeout=self.timeout)
            return {"ok": True, "revision": asdict(state.revision)}
        with co._condition:
            base = self._check_revision(revision)
            if self._unbound_layout is None or self._unbound_layout[0] != base:
                raise RevisionConflict("Read the failed layout before repairing it")
            captured = self._unbound_layout[1]
            try:
                captured.layer()
            except ValueError:
                pass
            else:
                raise ValueError("Wait for model metadata before editing a valid layout")
            with stage_layout(co.project.root, co.project.layout, FileLayer(layer)) as staged:
                backup_layout(co.store, captured)
                staged.replace(expected=captured)
                repaired = co.store.create_revision(
                    {"layout_repair": staged.replacement.digest}, expected=base, revoke_active=True
                )
            self._unbound_layout = None
        return {"ok": True, "revision": asdict(repaired)}

    async def _rescan(self, message):
        body = message["body"]
        if set(body) - {"retry"} or type(body.get("retry", False)) is not bool:
            raise ValueError("Rescan accepts only a retry boolean")
        base = self._check_revision(message["revision"])
        await self.session.rescan(retry=body.get("retry", False), expected=base)
        return {"ok": True}

    async def command(self, message):
        kind = message["type"]
        if kind in EXPERIMENT_COMMANDS:  # They fence on run and store state, not on the project revision.
            return await self._outcome(asyncio.to_thread(self.experiments, kind, message["body"]))
        async with self.commands:
            if kind == "project.rescan":
                return await self._outcome(self._rescan(message))
            return await self._outcome(asyncio.to_thread(self._command, message))

    async def _outcome(self, answer):
        """What ``answer`` returns, or the error that the browser shows instead."""
        try:
            return self._body(await answer)
        except (ValueError, KeyError, TypeError, OSError, RuntimeError, sqlite3.Error) as error:
            code = (
                "revision_conflict"
                if isinstance(error, RevisionConflict)
                else "stale_attempt"
                if isinstance(error, StaleAttempt)
                else "validation_failed"
                if isinstance(error, (ValueError, KeyError, TypeError))
                else "failed"
            )
            revision = self.coordinator.store.current_revision()
            return {
                "ok": False,
                "error": {"code": code, "message": str(error)[:4096]},
                "revision": None if revision is None else asdict(revision),
            }

    async def _pump(self):
        """Pass the coordinator's events on to the browsers until the server stops.

        An event that fails on the way is reported to them as an ``error``, and the loop goes on.
        """
        while True:
            outdated = set()
            for event in self.coordinator.events():
                try:
                    outdated |= await self._announce(event)
                except Exception as error:
                    self._report(error)
                    outdated.add("state")
            try:
                await self._refresh(outdated)
            except Exception as error:
                self._report(error)
            await asyncio.sleep(0.05)

    def _report(self, error):
        self.hub.notify("error", {"kind": "studio", "message": f"{type(error).__name__}: {error}"[:4096]})

    async def _refresh(self, outdated):
        if not self.hub.connections:
            return
        if "workers" in outdated:
            workers = await asyncio.to_thread(self.experiments.workers)
            self.hub.notify("workers_state", self._body(workers))
        if "state" in outdated:
            peers = tuple(self.hub.connections)
            state = await self.state()
            for peer in peers:
                self.hub.send(peer, "state", state)

    async def _announce(self, event):
        """Notify the browsers of one event; the set names what is outdated after it: ``state``, ``workers``."""
        co = self.coordinator
        kind, body, key = event["type"], event["body"], event["key"]
        slot = INTERACTIVE
        if key is None:
            current = await asyncio.to_thread(co.store.current_revision)
            revision = None if current is None else asdict(current)
        else:
            origin = await asyncio.to_thread(self._attempt_origin, key)
            if origin is None:
                return set()
            revision, slot = origin
        if kind in ("experiment_state", "experiment_progress"):
            outdated = {"workers"} if kind == "experiment_progress" else set()
            state = await asyncio.to_thread(self._run_state, body)
            if state is not None:
                outdated.add("state")
                self.hub.notify("experiment_state", state, revision=revision)
            if kind == "experiment_progress":
                self.hub.notify(kind, self._body(body), revision=revision, run_id=body["run_id"])
            return outdated
        if kind == "slot_state":  # A slot backing off from an unreachable worker.
            return {"workers"}
        if kind == "replay_state":
            self.hub.notify(kind, body, revision=revision, key=key)
            return {"state", "workers"}
        if slot != INTERACTIVE:
            # The state and progress of replications and replays reach clients as experiment and replay
            # notifications, and their traces can be opened once committed. Only their errors are passed on.
            if kind in ("diagnostics", "cleanup_error"):
                body = {"kind": kind, **body, "slot": slot}
                self.hub.notify("error", self._body(body), revision=revision, key=key)
            return {"workers"} if kind in _RUN_STATES else set()
        if kind == "trace_available":
            body = {
                **body,
                "attempt": key["attempt_id"],
                "url": f"/api/prefix/{key['attempt_id']}/{body['generation']}",
            }
        elif kind == "heartbeat":
            kind = "progress"
            self.progress = {"attempt_id": key["attempt_id"], "body": body}
        elif kind == "model_info":
            metadata = await asyncio.to_thread(read_document, body["document"], "model-info")
            body = {"metadata": self.references.put(metadata)}
        elif kind in _RUN_STATES:
            body = {"status": "succeeded" if kind == "result" else kind, "details": body}
            kind = "run_state"
        elif kind == "resync" or kind == "studio_state":
            return {"state"}
        elif kind in ("diagnostics", "cleanup_error"):
            body = {"kind": kind, **body}
            kind = "error"
        self.hub.notify(kind, self._body(body), revision=revision, key=key)
        return set() if kind in ("progress", "trace_available") else {"state"}

    def _run_state(self, event):
        """The ``experiment_state`` of a command or progress event whose run status was not announced yet."""
        run_id, status = event["run_id"], event["status"]
        if self._run_states.get(run_id) == status:
            return None
        if status == "deleted":
            self._run_states[run_id] = status
            return event
        try:
            summary = run_summary(self.coordinator.store, run_id)
        except KeyError:
            return None  # Deleted meanwhile; the delete announces it.
        if summary["status"] != status:
            return None  # A newer event of this run carries the newer status.
        self._run_states[run_id] = status
        return summary

    def _attempt_origin(self, key):
        """The attempt's original input revision and its slot, or ``None`` for an unknown attempt."""
        with self.coordinator.store._transaction() as db:
            row = db.execute(
                "SELECT r.number,r.digest,a.slot FROM revisions r JOIN attempts a ON a.revision=r.number "
                "WHERE a.id=? AND a.request_id=? AND a.generation=?",
                (key["attempt_id"], key["request_id"], key["generation"]),
            ).fetchone()
        return None if row is None else ({"number": row["number"], "digest": row["digest"]}, row["slot"])

    def _range_source(self, attempt, generation):
        if re.fullmatch(r"[a-f0-9]{32}", attempt) is None or not generation.isdecimal():
            raise KeyError("Unknown trace")
        generation = int(generation)
        store = self.coordinator.store
        with store._transaction() as db:
            row = db.execute("SELECT request_id,generation FROM attempts WHERE id=?", (attempt,)).fetchone()
            if row is None:
                raise KeyError("Unknown attempt")
            key = AttemptKey(row[0], attempt, row[1])
            committed = db.execute("SELECT 1 FROM results WHERE attempt=?", (attempt,)).fetchone() is not None
            if not committed:
                store._require_active(db, key)
            receipt = db.execute(
                "SELECT offset+length,prefix_hash FROM receipts WHERE attempt=? AND sequence=? AND stream='trace'",
                (attempt, generation),
            ).fetchone()
            if receipt is None:
                raise KeyError("Unknown prefix")
            length, digest = receipt
            if committed:
                full = self._prefix(db, attempt)
                files = [
                    ImmutableFile(store.root / "results" / attempt / "run.simtrace", full["length"], full["sha256"])
                ]
            else:
                rows = db.execute(
                    "SELECT id,offset,length,sha256 FROM receipts WHERE attempt=? AND stream='trace' "
                    "AND sequence<=? ORDER BY offset",
                    (attempt, generation),
                ).fetchall()
                files, offset = [], 0
                for item in rows:
                    if item["offset"] != offset:
                        raise ValueError("Trace receipt gap")
                    files.append(
                        ImmutableFile(segment_file(store, attempt, item["id"]), item["length"], item["sha256"])
                    )
                    offset += item["length"]
                if offset != length:
                    raise ValueError("Trace receipt length mismatch")

        def authorize():
            with store._transaction() as db:
                if db.execute("SELECT 1 FROM results WHERE attempt=?", (attempt,)).fetchone() is None:
                    store._require_active(db, key)

        return RangeSource(files, length, authorize=authorize), f'"{attempt}:{generation}:{length}:{digest}"'

    def refuse(self, message, status, headers=None):
        return _json({"error": message}, status, headers)

    def api(self, path, endpoint, *, methods=("GET", "HEAD")):
        """A route for a browser with the session secret, where the errors of ``endpoint`` become the answers below."""

        async def answered(request):
            try:
                return await endpoint(request)
            except StaleAttempt:
                return self.refuse("Provisional trace was invalidated", 410)
            except RevisionConflict:
                current = self.coordinator.store.current_revision()
                return _json(
                    {"error": "revision_conflict", "revision": None if current is None else asdict(current)}, 409
                )
            except KeyError:
                return self.refuse("Reference unavailable; resynchronize state", 410)
            except (ValueError, TypeError, OSError) as error:
                return self.refuse(str(error)[:4096], 400)

        return self.route(path, answered, methods=methods, locked="Open a fresh terminal link")

    async def unknown(self, request):
        return self.refuse("Unknown resource", 404)

    async def get_state(self, request):
        return _json(await asyncio.to_thread(self.snapshot))

    async def get_reference(self, request):
        identity = request.path_params["identity"]
        data = self.references.get(identity)
        headers = {**response_headers(), "ETag": f'"{identity}"', "Content-Length": str(len(data))}
        if request.method == "HEAD":
            return Response(media_type="application/json", headers=headers)
        chunks = (data[offset : offset + (1 << 20)] for offset in range(0, len(data), 1 << 20))
        return StreamingResponse(chunks, media_type="application/json", headers=headers)

    async def get_prefix(self, request):
        attempt, _, generation = request.path_params["address"].partition("/")
        source, etag = await asyncio.to_thread(self._range_source, attempt, generation)
        if request.headers.get("if-match", etag) != etag:
            return self.refuse("Trace identity changed", 412)
        raw = request.headers.get("range")
        return await self.ranged(request, raw, source.length, etag, source.chunks, validate=source.validate)

    async def put_layout(self, request, *, save):
        for name in ("x-simulatte-command", "x-simulatte-revision"):
            if len(request.headers.getlist(name)) != 1:
                raise ValueError("Layout PUT requires unique command and revision headers")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > LayoutLimits().max_file_bytes:
                return self.refuse("Layout byte limit exceeded", 413)
            raw.extend(chunk)
        layer = parse_layout(bytes(raw)).to_dict()
        message = {
            "id": request.headers["x-simulatte-command"],
            "revision": json.loads(request.headers["x-simulatte-revision"]),
            "body": layer,
        }
        if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", message["id"]) is None:
            raise ValueError("Layout PUT requires a command id")
        if not save:
            # Read-only, so it takes no lock: run.cancel does not wait while the model builds its preview.
            return _json(await self._outcome(asyncio.to_thread(self._validate_layout, message["revision"], layer)))
        # A retry repeats the id and the content, and gets the outcome of the first request.
        async with self.commands:
            result = self.http_commands.get(message)
            if result is None:
                result = await asyncio.to_thread(self._write_layout, message["revision"], layer)
                self.http_commands.put(message, result)
        return _json(result)
