"""Fresh-process execution must await durable readiness and publish verified bytes."""

from __future__ import annotations

import os
import sysconfig
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from simulatte._wire import unpack
from simulatte.execution.publication import ResultProposal, publish
from simulatte.execution.receipts import SegmentReceiver
from simulatte.execution.references import write_document
from simulatte.execution.schema import ExecutionRequest, ResolvedManifest, _plain, request_id
from simulatte.execution.snapshot import freeze_runtime
from simulatte.execution.store import RunStore
from simulatte.layout.identity import layout_hash
from simulatte.stopping import Horizon
from tests.execution._worker_harness import WorkerHarness, inspected, inspection

LAYOUT = {"schema_version": "1.0"}

MODEL = """from dataclasses import dataclass
from pathlib import Path
import simulatte
@dataclass(frozen=True)
class Params:
    n: int = 2
@simulatte.model(params=Params, horizon=2)
def build(env, layout, params):
    def process():
        yield env.timeout(1)
        (env.artifacts_dir / "answer.txt").write_text(str(params.n))
    env.process(process())
"""


def runtime_evidence(tmp_path, trusted_hash):
    from simulatte.execution.hashing import canonical_hash
    from simulatte.execution.runtime import describe_runtime

    roots = list(dict.fromkeys(sysconfig.get_path(name) for name in ("purelib", "platlib")))
    evidence = describe_runtime(roots)
    requested = {
        "facts": evidence["facts"],
        "dependencies_hash": canonical_hash("dependencies-v1", evidence["dependencies"]),
        "trusted_runtime_hash": trusted_hash,
    }
    config = {
        "runtime_ref": write_document(tmp_path / "runtime-documents", "runtime", evidence),
        "distribution_roots": roots,
    }
    return requested, config


def run_fixture(tmp_path, model=MODEL, *, action="run"):
    project, snapshot, documents = tmp_path / "project", tmp_path / "snapshot", tmp_path / "documents"
    project.mkdir()
    snapshot.mkdir()
    (snapshot / "plant.py").write_text(model)
    runtime = freeze_runtime(Path(__file__).resolve().parents[2] / "src" / "simulatte", project)
    requested_runtime, runtime_config = runtime_evidence(tmp_path, runtime.content_hash)
    config = {
        **runtime_config,
        "project_root": str(project),
        "snapshot_root": str(snapshot),
        "snapshot_roots": [str(snapshot)],
        "external_roots": [str(runtime.root), sysconfig.get_path("purelib")],
        "reference": "plant.py:build",
        "layout_ref": write_document(documents, "layout", LAYOUT),
    }
    request = ExecutionRequest(
        model="plant.py:build",
        source_hash="a" * 64,
        input_hash="b" * 64,
        layout_hash=layout_hash("file", LAYOUT),
        layout_revision=1,
        parameters={"n": 7},
        seed=42,
        stopping=Horizon(2).to_dict(),
        runtime=requested_runtime,
    )
    worker = WorkerHarness()
    store = RunStore.open(tmp_path / ".simulatte")
    key = store.assign(request, store.create_revision({"source": "a"}))
    receiver = SegmentReceiver(store, key)
    try:
        assert worker.receive().type == "hello"
        inspection_key, reference = inspection(documents, "plant.py:build", requested_runtime)
        worker.send("inspect", {"config": config, "inspection_ref": reference}, key=inspection_key)
        config["expected_metadata_ref"] = write_document(documents, "model-info", inspected(worker, inspection_key)[0])
        store.transition(key, "preparing")
        reference = write_document(documents, "request", request.to_dict())
        worker.send("run", {"config": config, "request_ref": reference, "timeout": 10}, key=key)
        ready = None
        acknowledged = False
        terminal = None
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            message = worker.receive(5)
            if message.type in ("trace_chunk", "artifact_fragment"):
                receipt = receiver.receive(
                    _plain(message.body["segment"]), message.body["fragment_offset"], message.payload
                )
                worker.send("ack", asdict(receipt), key=key)
            elif message.type == "ready":
                ready = message.body
                assert ready["simulation_time"] == 0
                assert request_id(request) == message.envelope["request_id"]
            elif message.type in ("result", "error", "cancelled"):
                terminal = message
                break
            if ready is not None and not acknowledged:
                try:
                    resolved_path = receiver.segment_path(ready["resolved"]["id"])
                except KeyError:
                    continue
                prefix = receiver.prefix()
                if prefix is None or prefix.length < ready["trace_length"]:
                    continue
                resolved = _plain(unpack(resolved_path.read_bytes()))
                assert resolved["schema"] == 1
                acknowledged = True
                if action == "cancel_ready":
                    worker.send("cancel", {}, key=key)
                else:
                    store.transition(key, "ready")
                    store.transition(key, "running")
                    worker.send("ready_ack", {}, key=key)
        assert terminal is not None
        if action != "run":
            return terminal, ready
        assert terminal.type == "result", terminal.body
        assert acknowledged
        data = _plain(unpack(receiver.segment_path(terminal.body["proposal"]["id"]).read_bytes()))
        manifest = data.pop("resolved_manifest")
        manifest.pop("schema")
        data.pop("schema")
        assert data["final_imports"]
        proposal = ResultProposal(**data, resolved_manifest=ResolvedManifest(**manifest))
        store.transition(key, "finalizing")
        result = publish(store, key, proposal)
        assert (result.path / "artifacts" / "answer.txt").read_text() == "7"
        return result, ready
    finally:
        worker.close()
        store.close()


def test_fresh_child_runs_only_after_durable_ready_and_publishes(tmp_path):
    result, ready = run_fixture(tmp_path)
    assert result.fingerprint["digest"]
    assert ready is not None


def test_cancel_at_ready_does_not_run_processes(tmp_path):
    terminal, ready = run_fixture(tmp_path, action="cancel_ready")
    assert ready is not None
    assert terminal.type == "cancelled"


@pytest.mark.parametrize("body", ["env.run(until=1)", "raise RuntimeError('build failed')"])
def test_invalid_build_never_becomes_ready(tmp_path, body):
    model = MODEL[: MODEL.index("    def process():")] + "    " + body + "\n"
    terminal, ready = run_fixture(tmp_path, model, action="error")
    assert terminal.type == "error"
    assert ready is None


def local_driver(tmp_path, monkeypatch, build, *, change=None, send_hook=None, control=None):
    """Keep real environment, recorder and spool; replace only process-local import setup."""
    from dataclasses import dataclass
    from types import SimpleNamespace

    from simulatte.execution import driver
    from simulatte.execution.control import Control
    from simulatte.execution.schema import AttemptKey
    from simulatte.execution.spool import Spool
    from simulatte.model import model

    @dataclass(frozen=True)
    class Params:
        n: int = 2

    decorated = model(params=Params, horizon=2)(build)
    metadata = {"models": [{"name": "build"}], "selected": "build"}
    monkeypatch.setattr(
        driver,
        "load_configuration",
        lambda config: (metadata, decorated, SimpleNamespace(audit=lambda: {"fixture": "snapshot:plant.py"})),
    )
    control = control or Control()
    spool = Spool(tmp_path / "spool", control=control)
    requested_runtime, runtime_config = runtime_evidence(tmp_path, "f" * 64)
    request = ExecutionRequest(
        model="plant.py:build",
        source_hash="a" * 64,
        input_hash="b" * 64,
        layout_hash=layout_hash("file", LAYOUT),
        layout_revision=1,
        parameters={"n": 7},
        seed=42,
        stopping=Horizon(2).to_dict(),
        runtime=requested_runtime,
    )
    key = AttemptKey(request_id(request), "a" * 32, 1)
    documents = tmp_path / "documents"
    config = {
        **runtime_config,
        "reference": request.model,
        "expected_metadata_ref": write_document(documents, "model-info", metadata),
        "layout_ref": write_document(documents, "layout", LAYOUT),
        "attempt_dir": str(tmp_path),
    }
    if change:
        request, key, config = change(request, key, config)
    messages = []

    def send(kind, body):
        messages.append((kind, body))
        if send_hook:
            send_hook(kind, body, control)
        elif kind == "ready":
            control.ack_ready()

    result = driver.execute(config, request.to_dict(), key, control, spool, send)
    proposal = next(segment for segment in spool.ready() if segment.id == result["id"])
    return _plain(unpack(proposal.path.read_bytes())), spool, messages


def test_local_driver_artifact_streams_and_final_import_audit(tmp_path, monkeypatch):
    def build(env, layout, params):
        (env.artifacts_dir / "empty").touch()
        (env.artifacts_dir / "answer").write_bytes(b"x" * ((1 << 20) + 3))

    proposal, spool, messages = local_driver(tmp_path, monkeypatch, build)
    assert [item["length"] for item in proposal["artifacts"]] == [(1 << 20) + 3, 0]
    assert proposal["final_imports"] == {"fixture": "snapshot:plant.py"}
    assert [kind for kind, body in messages].count("ready") == 1
    assert len([part for part in spool.ready() if part.stream == "artifact/answer"]) == 2


@pytest.mark.parametrize(
    "failure",
    [
        "identity",
        "model",
        "metadata",
        "kpi",
        "advance",
        "return",
        "generator",
        "coroutine",
        "ready_cancel",
        "process",
        "symlink",
        "directory_symlink",
    ],
)
def test_driver_failures_cannot_propose_a_result(tmp_path, monkeypatch, failure):
    from dataclasses import replace

    from simulatte.execution.control import Cancelled
    from simulatte.execution.schema import AttemptKey

    def build(env, layout, params):
        if failure == "advance":
            env.run(until=1)
        if failure == "return":
            return 1
        if failure == "generator":
            return (value for value in ())
        if failure == "coroutine":

            async def coro():
                pass

            return coro()
        if failure in ("symlink", "directory_symlink"):
            (env.artifacts_dir / "link").symlink_to(
                tmp_path if failure == "directory_symlink" else __file__,
                target_is_directory=failure == "directory_symlink",
            )
        if failure == "process":

            def process():
                yield env.timeout(1)
                raise RuntimeError("process failed")

            env.process(process())

    def change(request, key, config):
        if failure == "identity":
            key = AttemptKey("b" * 64, key.attempt_id, key.generation)
        if failure == "model":
            config["reference"] = "other.py:build"
        if failure == "metadata":
            other = {"models": [], "selected": "build"}
            config["expected_metadata_ref"] = write_document(tmp_path / "documents", "model-info", other)
        if failure == "kpi":
            request = replace(request, kpis=("unknown/value",))
            key = AttemptKey(request_id(request), key.attempt_id, key.generation)
        return request, key, config

    def send(kind, body, control):
        if kind == "ready":
            if failure == "ready_cancel":
                control.cancel()
            else:
                control.ack_ready()

    with pytest.raises((ValueError, RuntimeError, Cancelled)):
        local_driver(tmp_path, monkeypatch, build, change=change, send_hook=send)


def test_metadata_segment_rejects_oversize_before_reservation(tmp_path):
    from simulatte.execution.driver import metadata_segment
    from simulatte.execution.spool import Spool

    spool = Spool(tmp_path / "spool", max_segment_bytes=32)
    with pytest.raises(ValueError, match="metadata exceeds"):
        metadata_segment(spool, "result-proposal", {"too_big": "x" * 40})
    assert spool.stats()["bytes"] == spool.stats()["files"] == 0


@pytest.mark.parametrize("failure", ["saturated", "disconnected", "recorder"])
def test_progress_is_coalescible_but_transport_or_recorder_failure_is_fatal(tmp_path, monkeypatch, failure):
    from simulatte.execution import driver

    def build(env, layout, params):
        time.sleep(0.25)

    def send(kind, body, control):
        if kind == "progress":
            raise BufferError("full") if failure == "saturated" else OSError("gone")
        if kind == "ready":
            control.ack_ready()

    if failure == "recorder":

        def broken(*args, **kwargs):
            raise ValueError("cannot create recorder")

        monkeypatch.setattr(driver, "TraceRecorder", broken)
    if failure == "saturated":
        proposal, _, _ = local_driver(tmp_path, monkeypatch, build, send_hook=send)
        assert proposal["simulation_manifest"]["stopping_policy"]["horizon"] == 2
    else:
        with pytest.raises((OSError, ValueError)):
            local_driver(tmp_path, monkeypatch, build, send_hook=send)


@pytest.mark.parametrize("when", ["before", "during", "after", "collision"])
def test_artifact_mutation_and_name_collisions_are_refused(tmp_path, monkeypatch, when):
    from simulatte.execution import driver
    from simulatte.execution.spool import Spool

    root = tmp_path / "artifacts"
    root.mkdir()
    path = root / "a"
    path.write_bytes(b"original")
    spool = Spool(tmp_path / "spool")
    original, open_descriptor, open_file = Path.open, os.open, os.fdopen
    descriptors = []
    if when == "collision":
        (root / "A").write_bytes(b"second file on case-sensitive filesystems")
        monkeypatch.setattr(driver.os, "walk", lambda *a, **kw: [(root, [], ["a", "A"])])
    else:

        class Changed:
            def __init__(self, file):
                self.file = file

            def __enter__(self):
                return self

            def read(self, size):
                data = self.file.read(size)
                if when == "during" and data:
                    with original(path, "ab") as output:
                        output.write(b"changed")
                    # Once only; otherwise appending extends this read forever.
                    self.read = self.file.read
                return data

            def fileno(self):
                return self.file.fileno()

            def __exit__(self, *args):
                self.file.close()
                if when == "after":
                    path.write_bytes(b"changed")

        def open_path(name, *args, **kwargs):
            if name == path and when == "before":
                # Replace between stat and open; Windows disallows unlinking an open file.
                path.unlink()
                path.write_bytes(b"replacement")
            descriptor = open_descriptor(name, *args, **kwargs)
            if name == path:
                descriptors.append(descriptor)
            return descriptor

        def open_changed(descriptor, *args, **kwargs):
            file = open_file(descriptor, *args, **kwargs)
            return Changed(file) if descriptor in descriptors else file

        monkeypatch.setattr(os, "open", open_path)
        monkeypatch.setattr(os, "fdopen", open_changed)
    with pytest.raises(ValueError, match="changed|collide"):
        driver._artifacts(root, spool)


def test_driver_selected_kpis_and_finite_empty_population(tmp_path, monkeypatch):
    from dataclasses import replace

    from simulatte.execution.schema import AttemptKey
    from simulatte.stopping import FinitePopulation, Population
    from tests.core.test_kpi import _desk_system

    for finite in (False, True):
        root = tmp_path / str(finite)
        root.mkdir()

        def build(env, layout, params):
            if finite:
                Population(env)
            else:
                _desk_system(env, jobs=[(0, 1)])

        def change(request, key, config):
            request = (
                replace(request, stopping=FinitePopulation(arrivals=0, safety_limit=2).to_dict())
                if finite
                else replace(request, kpis=("desk/flow_time",))
            )
            return request, AttemptKey(request_id(request), key.attempt_id, key.generation), config

        proposal, _, _ = local_driver(root, monkeypatch, build, change=change)
        assert proposal["fingerprint"]["kpis"] == ({} if finite else {"desk/flow_time": 1})


def test_driver_records_the_instant_and_kpis_of_a_run_failure_for_the_child(tmp_path, monkeypatch):
    from dataclasses import replace

    from simulatte.execution.control import Control
    from simulatte.execution.schema import AttemptKey
    from simulatte.failures import Diagnosis, RunFailure, fail
    from tests.core.test_kpi import _desk_system

    for selected in ((), ("desk/flow_time",)):
        root = tmp_path / str(len(selected))
        root.mkdir()

        def build(env, layout, params):
            _desk_system(env, jobs=[(0, 1)])

            def process():
                yield env.timeout(1.5)
                fail(env, "deadlock", "stuck", Diagnosis(time=env.now, vehicles=("a",)))

            env.process(process())

        def change(request, key, config):
            request = replace(request, kpis=selected)
            return request, AttemptKey(request_id(request), key.attempt_id, key.generation), config

        control = Control()
        with pytest.raises(RunFailure):
            local_driver(root, monkeypatch, build, change=change, control=control)
        assert control.failure_report is not None
        assert control.failure_report["time"] == 1.5
        assert control.failure_report["kpis"] == (
            {"desk/flow_time": 1.0}
            if selected
            else {"desk/completed": 1.0, "desk/flow_time": 1.0, "desk/flow_time_by_arrival": 1.0}
        )


def test_a_time_weighted_kpi_of_a_failed_run_covers_the_window_up_to_the_failure(tmp_path, monkeypatch):
    from typing import ClassVar

    from simulatte.execution.control import Control
    from simulatte.failures import Diagnosis, RunFailure, fail
    from simulatte.kpi import KPI, Collector, TimeWeighted
    from tests.core.test_kpi import _desk_system

    class Level(Collector):
        kpis: ClassVar[tuple[KPI, ...]] = (KPI("level", unit="units", observation="time_weighted"),)

        def __init__(self, scope):
            super().__init__(scope)
            self.signal = None

        def on_activate(self):
            self.signal = TimeWeighted(self.window.start, 1.0)

        def scalar_values(self):
            window = self.window
            return {"level": self.signal.mean(window.start, window.end)}

    def build(env, layout, params):
        desk, _ = _desk_system(env, jobs=[])
        level = Level(desk).attach(env)

        def process():
            yield env.timeout(1)
            level.signal.update(env.now, 3.0)
            yield env.timeout(0.5)
            fail(env, "stalled", "stuck", Diagnosis(time=env.now))

        env.process(process())

    control = Control()
    with pytest.raises(RunFailure):
        local_driver(tmp_path, monkeypatch, build, control=control)
    assert control.failure_report is not None
    # One unit over [0, 1) and three over [1, 1.5): the mean over [0, 1.5], not over the planned horizon of 2.
    assert control.failure_report["time"] == 1.5
    assert control.failure_report["kpis"]["desk/level"] == pytest.approx((1.0 * 1 + 3.0 * 0.5) / 1.5)


def test_driver_has_no_report_for_failures_it_did_not_see(tmp_path, monkeypatch):
    from simulatte.execution.control import Control
    from simulatte.failures import Diagnosis, RunFailure, fail

    def failing_build(env, layout, params):
        fail(env, "stalled", "during build", Diagnosis(time=0))

    def erroring_build(env, layout, params):
        def process():
            yield env.timeout(1)
            raise ValueError("model error")

        env.process(process())

    for build, error in ((failing_build, RunFailure), (erroring_build, ValueError)):
        control = Control()
        root = tmp_path / error.__name__
        root.mkdir()
        with pytest.raises(error):
            local_driver(root, monkeypatch, build, control=control)
        assert control.failure_report is None


def test_driver_resolves_verified_metadata_and_layout_documents(tmp_path, monkeypatch):
    def build(env, layout, params):
        pass

    proposal, _, _ = local_driver(tmp_path, monkeypatch, build)
    assert proposal["resolved_manifest"]["layout"]["schema_version"] == "1.0"


def test_execution_requires_measured_runtime_evidence_before_model_import(tmp_path, monkeypatch):
    built = []

    def build(env, layout, params):
        built.append(True)

    def omit(request, key, config):
        config.pop("runtime_ref")
        return request, key, config

    with pytest.raises(ValueError, match="runtime evidence"):
        local_driver(tmp_path, monkeypatch, build, change=omit)
    assert not built
