"""Headless `simulatte experiment` and `store prune` commands: one JSON envelope, the exit codes of the other
commands, core install."""

from __future__ import annotations

import hashlib
import json
import sys
from unittest.mock import patch

from simulatte.cli import main
from simulatte.execution import coordinator as m
from simulatte.execution.slots import SlotConfig
from simulatte.execution.store import RunStore, _blob
from simulatte.experiments import load_experiment
from tests.execution.test_coordinator import project
from tests.execution.test_scheduler import FAILING, SLOW, attempts, write_experiment
from tests.execution.test_store_slots import DEFINITION, configurations, replications
from tests.waiting import until

NO_WEB = {"starlette": None, "uvicorn": None, "watchfiles": None, "websockets": None}


def envelope(capsys):
    out = capsys.readouterr().out
    assert out.count("\n") == 1, out
    return json.loads(out)


def test_experiment_run_status_delete_and_prune_without_web(tmp_path, capsys):
    spec = project(tmp_path)
    path = write_experiment(spec.root, replications={"count": 2})
    root = str(spec.root)
    with patch.dict(sys.modules, NO_WEB):
        assert main(["experiment", "run", str(path), "--project", root, "--local-slots", "2", "--json"]) == 0
        result = envelope(capsys)
        assert result["status"] == "completed" and result["counts"]["succeeded"] == 4
        run_id = result["run_id"]
        assert main(["experiment", "status", run_id, "--project", root, "--json"]) == 0
        status = envelope(capsys)
        assert status["run_id"] == run_id and [c["counts"]["succeeded"] for c in status["configurations"]] == [2, 2]
        assert main(["experiment", "status", "--project", root, "--json"]) == 0
        (listed,) = envelope(capsys)["runs"]
        assert listed["run_id"] == run_id and listed["status"] == "completed"
        assert main(["experiment", "status", run_id, "--project", root]) == 0
        assert "n=3/base" in capsys.readouterr().out
        # The tiny model reports no KPIs: the table is empty. Then store scalars by hand: n=3 and n=4 differ by 1.
        assert main(["experiment", "results", run_id, "--project", root, "--json"]) == 0
        assert envelope(capsys)["rows"] == []
        with RunStore.open(spec.root / ".simulatte") as store:
            items = store.replications(run_id)
            with store._transaction() as db:
                for item in items:
                    value = item["index"] * 2.5 + item["configuration"]
                    db.execute("INSERT INTO kpis VALUES (?,?,?)", (item["attempt"], "shop/wip", _blob(value)))
        assert main(["experiment", "results", run_id, "--project", root, "--baseline", "n=3/base"]) == 0
        table = capsys.readouterr().out
        assert "pointwise 95 % t intervals" in table and "paired differences, configuration - n=3/base" in table
        assert main(["experiment", "results", run_id, "--project", root, "--json"] + ["--baseline", "n=3/base"]) == 0
        report = envelope(capsys)
        assert report["pointwise"] is True and report["rows"][0]["estimate"]["state"] == "ok"
        assert (
            report["paired"][0]["estimate"]["mean"] == 1.0 and report["paired"][0]["estimate"]["state"] == "degenerate"
        )
        assert main(["experiment", "results", run_id, "--project", root, "--bonferroni", "--level", "0.9"]) == 0
        assert "Bonferroni-adjusted t intervals, 90 % family level (95 % each, 2 intervals)" in capsys.readouterr().out
        for extra in (["--baseline", "nowhere"], ["--level", "1.5"]):
            assert main(["experiment", "results", run_id, "--project", root, "--json", *extra]) == 2
            assert envelope(capsys)["status"] == "validation_failed"
        assert main(["experiment", "results", "0" * 64, "--project", root]) == 2
        assert "0" * 64 in capsys.readouterr().err
        assert main(["experiment", "cancel", run_id, "--project", root, "--json"]) == 2
        assert envelope(capsys)["status"] == "validation_failed"
        assert main(["experiment", "resume", run_id, "--project", root, "--json"]) == 2
        assert envelope(capsys)["status"] == "validation_failed"
        assert main(["store", "prune", "--dry-run", "--project", root, "--json"]) == 0
        pruned = envelope(capsys)
        assert pruned["dry_run"] is True and pruned["results"] == []
        with RunStore.open(spec.root / ".simulatte") as store:
            request = store.request(store.replications(run_id)[0]["request_id"])
        kept = {request.source_hash, request.input_hash, request.runtime["trusted_runtime_hash"]}
        assert not kept & set(pruned["snapshots"])
        assert main(["store", "prune", "--project", root]) == 0
        assert capsys.readouterr().out.startswith("removed 0 results")
        # Pruning leaves the store usable: the same file is the same, completed run.
        assert main(["experiment", "run", str(path), "--project", root, "--json"]) == 0
        assert envelope(capsys)["run_id"] == run_id
        assert main(["experiment", "delete", run_id, "--project", root, "--json"]) == 0
        deleted = envelope(capsys)
        assert deleted["status"] == "succeeded" and len(deleted["results"]) == 4
        assert main(["experiment", "status", run_id, "--project", root, "--json"]) == 2
        assert envelope(capsys)["status"] == "validation_failed"
        with RunStore.open(spec.root / ".simulatte") as store:
            with store._transaction() as db:
                assert db.execute("SELECT COUNT(*) FROM results").fetchone()[0] == 0
                assert db.execute("SELECT COUNT(*) FROM experiment_runs").fetchone()[0] == 0


def test_unknown_worker_exits_2_before_scheduling(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SIMULATTE_WORKERS", str(tmp_path / "none.toml"))
    spec = project(tmp_path)
    path = write_experiment(spec.root)
    command = ["experiment", "run", str(path), "--project", str(spec.root), "--workers", "local,nowhere", "--json"]
    assert main(command) == 2
    failure = envelope(capsys)
    assert failure["status"] == "validation_failed" and "nowhere" in failure["message"]
    with RunStore.open(spec.root / ".simulatte") as store:
        assert store.current_revision() is None
        with store._transaction() as db:
            assert db.execute("SELECT COUNT(*) FROM experiment_runs").fetchone()[0] == 0


def test_cancel_and_resume_paused_runs(tmp_path, capsys):
    spec = project(tmp_path, SLOW)
    root = str(spec.root)
    with RunStore.open(spec.root / ".simulatte") as store:
        stored = store.create_experiment_run(store.put_experiment(DEFINITION), {}, configurations(), replications())
    assert main(["experiment", "cancel", stored, "--project", root, "--json"]) == 0
    assert envelope(capsys) == {"status": "cancelled", "run_id": stored}
    with RunStore.open(spec.root / ".simulatte") as store:
        assert {item["status"] for item in store.replications(stored)} == {"cancelled"}
    path = write_experiment(spec.root, replications={"count": 2}, configurations={"grid": {"delay": [0.5]}})
    with m.Coordinator(spec, slots=SlotConfig(local=1)) as coordinator:
        run_id = coordinator.start_experiment(load_experiment(path))
        until(lambda: attempts(coordinator.store) != [])
    assert main(["experiment", "resume", run_id, "--project", root, "--local-slots", "1", "--json"]) == 0
    resumed = envelope(capsys)
    assert resumed["status"] == "completed" and resumed["counts"]["succeeded"] == 2


def test_interrupt_and_invalid_invocations(tmp_path, capsys):
    spec = project(tmp_path)
    path = write_experiment(spec.root)
    root = str(spec.root)

    def interrupt(self, *args, **kwargs):
        raise KeyboardInterrupt

    with patch.object(m.Coordinator, "start_experiment", interrupt):
        assert main(["experiment", "run", str(path), "--project", root, "--json"]) == 130
    assert envelope(capsys)["status"] == "cancelled"
    with patch.object(m.Coordinator, "wait_experiment", interrupt):
        assert main(["experiment", "run", str(path), "--project", root, "--local-slots", "1", "--json"]) == 130
    paused = envelope(capsys)
    assert paused["status"] == "paused" and paused["message"].endswith(f"experiment resume {paused['run_id']}")
    assert main(["experiment", "run", str(spec.root / "missing.experiment.json"), "--project", root, "--json"]) == 2
    assert envelope(capsys)["status"] == "validation_failed"
    assert main(["experiment", "run", str(path), "--project", root, "--local-slots", "0", "--json"]) == 2
    assert envelope(capsys)["status"] == "validation_failed"
    for action in ("status", "results", "resume", "cancel", "delete"):
        assert main(["experiment", action, "0" * 64, "--project", root]) == 2
        assert f"No experiment run {'0' * 64} in the run store of" in capsys.readouterr().err
    with RunStore.open(spec.root / ".simulatte"):
        assert main(["experiment", "status", "--project", root, "--json"]) == 1
        assert envelope(capsys)["status"] == "failed"


def test_failure_envelopes(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["experiment", "status", "--project", str(empty), "--json"]) == 2
    assert "No run store" in envelope(capsys)["message"]
    assert main(["store", "prune", "--project", str(empty), "--json"]) == 2
    assert envelope(capsys)["status"] == "validation_failed"
    spec = project(tmp_path)
    path = write_experiment(spec.root, replications={"count": 1}, configurations={"grid": {"n": [3]}})
    root = str(spec.root)

    def fatal(self, run_id, timeout=None):
        raise m.ExecutionFailure(None, "disk_full", {"message": "index full"})

    with patch.object(m.Coordinator, "wait_experiment", fatal):
        assert main(["experiment", "run", str(path), "--project", root, "--json"]) == 1
    failure = envelope(capsys)
    assert failure["status"] == "disk_full" and failure["run_id"]
    close = m.Coordinator.close

    def broken_close(self):
        close(self)
        raise RuntimeError("shutdown failed")

    with patch.object(m.Coordinator, "close", broken_close):
        assert main(["experiment", "run", str(path), "--project", root, "--json"]) == 1
    assert envelope(capsys) == {"status": "failed", "message": "shutdown failed"}
    with RunStore.open(spec.root / ".simulatte"):
        assert main(["store", "prune", "--project", root]) == 1
    assert "Another coordinator" in capsys.readouterr().err


# FAILING with its error a KeyError at seed 2, so two configurations each lose a different replication, and an
# artifact whose bytes depend on the seed alone, the shape of a plant's demand trace.
TWO_FAILURES = (
    FAILING.replace('raise ValueError("model error")', "pass")
    .replace(
        "    env.process(process())\n",
        "    env.process(process())\n    (env.artifacts_dir / 'demand.txt').write_text(str(env.seed))\n",
    )
    .replace(
        "            if env.seed == 1 and env.now == 30:\n",
        "            if env.seed == 2 and env.now == 30 and params.mode == 'error':\n"
        "                raise KeyError('model error on order 6')\n"
        "            if env.seed == 1 and env.now == 30:\n",
    )
)


def test_the_results_text_shows_the_kind_and_instant_of_each_failure_and_the_count_by_kind(tmp_path, capsys):
    """The replications without a result and the errors name the configuration by its label and keep the
    exception's type; the paired table counts the missing indices and those removed by a failure; a line says that
    the pointwise rows are over different replications; and each artifact's sha256 is listed by replication index."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.experiments import run

    spec = project(tmp_path, TWO_FAILURES)
    path = write_experiment(spec.root, configurations={"grid": {"mode": ["ok", "deadlock", "error"]}})
    summary = run(path, project=spec.root, slots=SlotConfig(local=2), timeout=60)
    root = str(spec.root)
    assert main(["experiment", "results", summary["run_id"], "--project", root, "--baseline", "mode=ok/base"]) == 0
    text = capsys.readouterr().out
    pointwise, rest = text.split("\n\npaired differences", 1)
    assert pointwise.splitlines()[-1] == (
        "the rows are over different replications: mode=ok/base n 3, mode=deadlock/base n 2, mode=error/base n 2; "
        "compare the configurations through the paired rows"
    )
    head, rule, *paired = rest.split("\n\n")[0].splitlines()[1:]
    assert head.split()[-2:] == ["missing", "removed_by_failure"]
    assert [row.split()[0] + " " + " ".join(row.split()[-2:]) for row in paired] == [
        "mode=deadlock/base 1 1",  # index 1 is missing on one side, removed by the deadlock
        "mode=error/base 1 0",  # index 2 is missing on one side, by an error that is not a run failure
    ]
    artifacts = text.split("artifacts by replication index, sha256 of each file:\n")[1].split("\n\n")[0].splitlines()
    digests = {index: "sha256:" + hashlib.sha256(str(index).encode()).hexdigest() for index in range(3)}
    assert [row.split() for row in artifacts[2:5]] == [
        ["0", "demand.txt", digests[0], "all"],
        ["1", "demand.txt", digests[1], "mode=ok/base,", "mode=error/base"],
        ["2", "demand.txt", digests[2], "mode=ok/base,", "mode=deadlock/base"],
    ]
    assert artifacts[5:] == ["demand.txt: the same in every configuration at each index"]
    assert "failures by kind: deadlock 1" in text
    head, *rows = text.split("replications without a result (2):\n")[1].splitlines()
    assert head.split() == ["configuration", "index", "status", "attempt", "failure", "stopped_at"]
    deadlock, error = (row.split() for row in rows[1:3])  # the first row is the table's rule
    assert deadlock[:3] == ["mode=deadlock/base", "1", "failed"] and deadlock[4:] == ["deadlock", "30"]
    assert error[:3] == ["mode=error/base", "2", "failed"] and error[4:] == ["-", "-"]
    assert text.endswith("errors:\nmode=error/base, replication 2: KeyError: 'model error on order 6'\n")
    assert main(["experiment", "results", summary["run_id"], "--project", root, "--json"]) == 0
    document = envelope(capsys)
    assert [bool(item["error"]) for item in document["missing"]] == [True, True]  # the deadlock's message, the error's
    assert document["missing"][1]["exception"] == "KeyError" and document["same_replications"] is False
    listed = {(item["configuration"], item["index"]): item["artifacts"] for item in document["replications"]}
    assert listed[0, 1] == listed[2, 1] == {"demand.txt": digests[1]} and listed[1, 1] == {}
