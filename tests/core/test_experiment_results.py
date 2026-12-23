"""Experiment reports: per-configuration intervals, paired comparisons and missing replications from a store."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from typing import Any

import pytest

from simulatte.execution import schema
from simulatte.execution.store import RunStore, _blob
from simulatte.experiments.results import ExperimentReport, Missing
from simulatte.statistics import bonferroni, t_quantile
from tests.execution.test_schema import request
from tests.execution.test_store_slots import DEFINITION, advance, fixture_copy

LABELS = ("x=1/base", "x=2/base")
# (configuration, index) -> KPI scalars, "failed" or "pending".
OUTCOMES = {
    (0, 0): {"shop/wip": 10.0, "shop/tp": 1.0},
    (0, 1): {"shop/wip": 12.0, "shop/tp": 2.0},
    (0, 2): {"shop/wip": 14.0, "shop/tp": None},  # reported as no observation
    (1, 0): {"shop/wip": 11.0, "shop/tp": 2.0},
    (1, 1): "failed",
    (1, 2): {"shop/wip": 17.0},
    (1, 3): "pending",
}


def seeded(configuration, index):
    return request(schema, seed=100 * configuration + index)


def failure(kind="deadlock", time=30.0, kpis=None):
    """The details a child writes for a replication that failed with a RunFailure."""
    return {
        "code": "run_failure",
        "failure": {
            "kind": kind,
            "diagnosis": {"time": time},
            "time": time,
            "kpis": {"shop/wip": 5.0} if kpis is None else kpis,
        },
    }


def build(store, outcomes=OUTCOMES, hashes=None, details=None, artifacts=None):
    """A run whose replications end as ``outcomes`` says; returns ``(run_id, attempts by replication)``.

    ``details`` maps a failed replication to the details of its attempt, ``artifacts`` a succeeded one to the
    ``{path: sha256}`` of its published artifacts."""
    configurations = [
        {"label": label, "parameters": {"x": float(x)}, "layout_hash": "c" * 64, "layout_ref": None}
        for x, label in enumerate(LABELS, start=1)
    ]
    replications = [
        {"configuration": c, "index": i, "seed": i, "content_ids": [schema.content_id(seeded(c, i))]}
        for c, i in outcomes
    ]
    run = store.create_experiment_run(store.put_experiment(DEFINITION), {}, configurations, replications)
    revision = store.current_revision()
    attempts = {}
    for (c, i), outcome in outcomes.items():
        if outcome == "pending":
            continue
        key = store.assign(
            replace(seeded(c, i), layout_revision=revision.number), revision, slot="local-1", pinned=True
        )
        store.bind_replication(run, c, i, key)
        attempts[c, i] = key.attempt_id
        if outcome == "failed":
            advance(store, key, "running")
            store.revoke(key, "failed", details=(details or {}).get((c, i)))
            store.set_replication_status(run, c, i, "failed", attempt=key.attempt_id)
            continue
        advance(store, key, "finalizing")
        manifest = {"simulation": {"dependencies": {"hash": (hashes or {}).get(c, "d" * 64)}}}
        with store._transaction() as db:
            db.execute("INSERT INTO results VALUES (?,?,?,?)", (key.attempt_id, _blob(manifest), _blob({}), 1.0))
            assert isinstance(outcome, dict)
            for name, value in outcome.items():
                db.execute("INSERT INTO kpis VALUES (?,?,?)", (key.attempt_id, name, _blob(value)))
            for path, digest in (artifacts or {}).get((c, i), {}).items():
                db.execute("INSERT INTO artifacts VALUES (?,?,?,?)", (key.attempt_id, path, 1, digest))
            db.execute("UPDATE attempts SET status='succeeded' WHERE id=?", (key.attempt_id,))
            db.execute("UPDATE slots SET active=NULL WHERE active=?", (key.attempt_id,))
        store.set_replication_status(run, c, i, "succeeded", attempt=key.attempt_id)
    return run, attempts


@pytest.fixture
def store(tmp_path):
    with RunStore.open(fixture_copy(tmp_path)) as opened:
        yield opened


def by_key(rows):
    return {(row.label, row.kpi): row for row in rows}


def test_table_reports_n_and_omits_intervals_below_two_observations(store):
    run, _ = build(store)
    rows = by_key(ExperimentReport(store, run).table(0.95))
    assert sorted(rows) == [(label, kpi) for label in LABELS for kpi in ("shop/tp", "shop/wip")]
    wip = rows["x=1/base", "shop/wip"]
    assert (wip.configuration, wip.n_succeeded) == (0, 3)
    assert (wip.estimate.n, wip.estimate.mean, wip.estimate.sd, wip.estimate.state) == (3, 12.0, 2.0, "ok")
    assert wip.estimate.half_width == pytest.approx(t_quantile(0.975, 2) * 2.0 / math.sqrt(3))
    # shop/tp is absent from replication 2 of configuration 0: it counts in n_succeeded but not in the estimate.
    assert (rows["x=1/base", "shop/tp"].n_succeeded, rows["x=1/base", "shop/tp"].estimate.n) == (3, 2)
    assert rows["x=1/base", "shop/tp"].estimate.mean == 1.5
    # One failed and one pending replication of configuration 1: two succeeded, one with shop/tp.
    assert rows["x=2/base", "shop/wip"].n_succeeded == 2
    assert rows["x=2/base", "shop/wip"].estimate.mean == 14.0
    single = rows["x=2/base", "shop/tp"].estimate
    assert (single.state, single.n, single.mean, single.lower, single.upper) == ("insufficient", 1, 2.0, None, None)


def test_missing_lists_unsuccessful_replications_with_status_and_attempt(store):
    run, attempts = build(store)
    assert ExperimentReport(store, run).missing() == [
        Missing(1, 1, "failed", attempts[1, 1], failure_kind=None, stopped_at=None, kpis=None),
        Missing(1, 3, "pending", None, failure_kind=None, stopped_at=None, kpis=None),
    ]


def test_paired_differences_pair_by_replication_index(store):
    run, _ = build(store)
    (tp, wip) = ExperimentReport(store, run).paired("x=1/base", 0.95)
    assert (wip.configuration, wip.label, wip.kpi) == (1, "x=2/base", "shop/wip")
    # b - a over indices 0 and 2; index 1 failed in configuration 1.
    assert wip.paired.differences == {0: 1.0, 2: 3.0}
    assert wip.paired.missing == [1]
    assert wip.paired.estimate.mean == 2.0 and wip.paired.estimate.n == 2
    assert tp.kpi == "shop/tp" and tp.paired.differences == {0: 1.0}
    assert tp.paired.missing == [1] and tp.paired.estimate.state == "insufficient"
    # The other direction flips the sign.
    reverse = ExperimentReport(store, run).paired("x=2/base", 0.95)
    assert reverse[1].configuration == 0 and reverse[1].paired.differences == {0: -1.0, 2: -3.0}


def test_unknown_baseline_and_run(store):
    run, _ = build(store)
    with pytest.raises(ValueError, match="nowhere"):
        ExperimentReport(store, run).paired("nowhere", 0.95)
    with pytest.raises(KeyError):
        ExperimentReport(store, "0" * 64)


def test_bonferroni_lowers_the_effective_level_and_clears_pointwise(store):
    run, _ = build(store)
    report = ExperimentReport(store, run)
    plain = report.to_dict(0.95)
    assert plain["pointwise"] is True and plain["m"] == 4 and plain["effective_level"] == 0.95
    adjusted = report.to_dict(0.95, baseline="x=1/base", bonferroni=True)
    assert adjusted["pointwise"] is False and adjusted["level"] == 0.95
    assert adjusted["m"] == 4 and adjusted["effective_level"] == pytest.approx(bonferroni(0.95, 4))
    assert {row["estimate"]["level"] for row in adjusted["rows"]} == {adjusted["effective_level"]}
    assert adjusted["paired_m"] == 2 and adjusted["paired_effective_level"] == pytest.approx(bonferroni(0.95, 2))
    assert {item["estimate"]["level"] for item in adjusted["paired"]} == {adjusted["paired_effective_level"]}
    wide = by_key(report.table(0.95, bonferroni=True))["x=1/base", "shop/wip"].estimate
    assert wide.half_width > by_key(report.table(0.95))["x=1/base", "shop/wip"].estimate.half_width


def test_to_dict_is_bounded_json_with_runtime_flags(store):
    run, attempts = build(store, hashes={1: "e" * 64})
    document = ExperimentReport(store, run).to_dict(0.9, baseline="x=1/base")
    assert json.loads(json.dumps(document, allow_nan=False)) == document
    assert document["run_id"] == run and document["status"] == "running" and document["level"] == 0.9
    assert document["missing"] == [
        {
            "configuration": 1,
            "index": 1,
            "status": "failed",
            "attempt": attempts[1, 1],
            "failure_kind": None,
            "stopped_at": None,
            "kpis": None,
            "diagnosis": None,
            "error": None,
            "exception": None,
        },
        {
            "configuration": 1,
            "index": 3,
            "status": "pending",
            "attempt": None,
            "failure_kind": None,
            "stopped_at": None,
            "kpis": None,
            "diagnosis": None,
            "error": None,
            "exception": None,
        },
    ]
    assert document["failures_by_kind"] == {}
    assert document["missing_total"] == 2
    assert document["same_replications"] is False  # configuration 1 has a result at 0 and 2, configuration 0 at 0 to 2
    assert document["replications"][:2] == [
        {
            "configuration": 0,
            "index": 0,
            "status": "succeeded",
            "attempt": attempts[0, 0],
            "artifacts": {},
            "artifacts_total": 0,
        },
        {
            "configuration": 1,
            "index": 0,
            "status": "succeeded",
            "attempt": attempts[1, 0],
            "artifacts": {},
            "artifacts_total": 0,
        },
    ]
    assert len(document["replications"]) == document["replications_total"] == len(OUTCOMES)
    assert [item["mixed_runtime"] for item in document["configurations"]] == [False, False]
    assert document["rows"][0] == {
        "configuration": 0,
        "label": "x=1/base",
        "kpi": "shop/tp",
        "n_succeeded": 3,
        "estimate": document["rows"][0]["estimate"],
    }
    first = document["paired"][0]
    assert set(first) == {"configuration", "label", "kpi", "n", "estimate", "missing", "removed_by_failure"}
    assert not {"paired", "paired_m", "baseline"} & set(ExperimentReport(store, run).to_dict(0.9))


def test_replications_can_be_listed_for_one_configuration(store, monkeypatch):
    from simulatte.experiments import results

    run, attempts = build(store)
    document = ExperimentReport(store, run).to_dict(configuration=1)
    assert [(item["configuration"], item["index"]) for item in document["replications"]] == [
        (1, 0),
        (1, 1),
        (1, 2),
        (1, 3),
    ]
    assert document["replications_total"] == 4 and document["replications"][1]["attempt"] == attempts[1, 1]
    # The cap applies after the filter, so a later configuration stays reachable.
    monkeypatch.setattr(results, "MAX_LISTED", 1)
    assert ExperimentReport(store, run).to_dict(configuration=1)["replications"][0]["configuration"] == 1
    invalid: tuple[Any, ...] = (2, -1, True, "1")
    for configuration in invalid:
        with pytest.raises(ValueError, match="configuration"):
            ExperimentReport(store, run).to_dict(configuration=configuration)


def test_mixed_runtime_flag_comes_from_the_scheduler_report(store):
    run, attempts = build(store, {(0, 0): {"shop/wip": 1.0}, (0, 1): {"shop/wip": 2.0}})
    with store._transaction() as db:
        db.execute(
            "UPDATE results SET manifest=? WHERE attempt=?",
            (_blob({"simulation": {"dependencies": {"hash": "f" * 64}}}), attempts[0, 1]),
        )
    document = ExperimentReport(store, run).to_dict()
    assert [item["mixed_runtime"] for item in document["configurations"]] == [True, False]


def test_missing_list_in_documents_is_bounded(store, monkeypatch):
    from simulatte.experiments import results

    monkeypatch.setattr(results, "MAX_LISTED", 1)
    run, _ = build(store)
    document = ExperimentReport(store, run).to_dict()
    assert len(document["missing"]) == 1 and document["missing_total"] == 2
    assert len(document["replications"]) == 1 and document["replications_total"] == len(OUTCOMES)


def test_run_without_results_has_no_rows(store):
    run, _ = build(store, {(0, 0): "pending", (1, 0): "pending"})
    report = ExperimentReport(store, run)
    assert report.table(0.95) == [] and report.paired("x=1/base", 0.95) == []
    document = report.to_dict()
    assert document["m"] == 0 and document["effective_level"] == 0.95
    assert len(document["missing"]) == 2


def test_a_run_failure_is_listed_with_kind_instant_and_kpis_and_counted_by_kind(store):
    outcomes = {(0, 0): {"shop/wip": 10.0}, (0, 1): "failed", (1, 0): "failed", (1, 1): "failed", (1, 2): "failed"}
    details = {
        (0, 1): failure("deadlock", 30.0, {"shop/wip": 7.5}),
        (1, 0): failure("battery_depleted", 12.5, {}),
        (1, 1): failure("deadlock", 8.0),
        (1, 2): {"code": "child_error", "message": "boom"},
    }
    run, attempts = build(store, outcomes, details=details)
    report = ExperimentReport(store, run)
    first, *others = report.missing()
    assert first == Missing(1, 0, "failed", attempts[1, 0], "battery_depleted", 12.5, {}, {"time": 12.5})
    assert [(item.failure_kind, item.stopped_at) for item in others] == [
        ("deadlock", 30.0),
        ("deadlock", 8.0),
        (None, None),
    ]
    assert others[0].kpis == {"shop/wip": 7.5} and others[2].kpis is None
    # Kinds sorted; the plain error is not counted; the failed replications stay out of every mean.
    assert report.failures() == {"battery_depleted": 1, "deadlock": 2}
    assert [row.n_succeeded for row in report.table(0.95)] == [1, 0]
    document = report.to_dict()
    assert json.loads(json.dumps(document, allow_nan=False)) == document
    assert list(document["failures_by_kind"].items()) == [("battery_depleted", 1), ("deadlock", 2)]
    assert document["missing"][0]["stopped_at"] == 12.5 and document["missing"][1]["kpis"] == {"shop/wip": 7.5}
    assert {item["index"]: item["status"] for item in document["replications"] if item["configuration"] == 1} == {
        0: "failed",
        1: "failed",
        2: "failed",
    }


def test_removed_by_failure_counts_indices_where_either_side_failed_with_a_run_failure(store):
    outcomes = {
        (0, 0): {"shop/wip": 10.0},
        (0, 1): "failed",
        (0, 2): {"shop/wip": 14.0},
        (0, 3): {"shop/wip": 15.0},
        (1, 0): {"shop/wip": 11.0},
        (1, 1): "failed",
        (1, 2): "failed",
        (1, 3): "failed",
    }
    details = {
        (0, 1): failure(),  # baseline fails with a RunFailure; so does the other side at 1
        (1, 1): failure("stalled"),
        (1, 2): failure("deadlock"),  # only the other side fails
        (1, 3): {"code": "child_error"},  # a plain error is missing but not removed by a failure
    }
    run, _ = build(store, outcomes, details=details)
    report = ExperimentReport(store, run)
    (row,) = report.paired("x=1/base", 0.95)
    assert row.paired.missing == [2, 3] and row.removed_by_failure == 2
    (reverse,) = report.paired("x=2/base", 0.95)
    assert reverse.paired.missing == [2, 3] and reverse.removed_by_failure == 2
    assert report.to_dict(baseline="x=1/base")["paired"][0]["removed_by_failure"] == 2


def test_a_run_failure_keeps_its_diagnosis_and_other_errors_have_none(store):
    """``Missing.diagnosis`` is the failure's diagnosis as the child stored it; None for any other error."""
    diagnosis = {"time": 12.5, "vehicles": ["agv-1"], "detail": {"arc": "A:1->L1", "needed": 0.25}}
    details = {
        (0, 0): {"code": "run_failure", "failure": {"kind": "battery_depleted", "diagnosis": diagnosis, "time": 12.5}},
        (0, 1): {"code": "child_error", "message": "boom"},
    }
    run, _ = build(store, {(0, 0): "failed", (0, 1): "failed"}, details=details)
    assert [item["failure_diagnosis"] for item in store.replications(run)] == [diagnosis, None]
    report = ExperimentReport(store, run)
    assert [item.diagnosis for item in report.missing()] == [diagnosis, None]
    document = report.to_dict()
    assert [item["diagnosis"] for item in document["missing"]] == [diagnosis, None]
    assert json.loads(json.dumps(document, allow_nan=False)) == document


def test_a_failure_without_kpis_reads_none_not_empty(store):
    details = {
        (0, 0): {"code": "run_failure", "failure": {"kind": "stalled", "diagnosis": {}, "time": 4.0, "kpis": None}}
    }
    run, _ = build(store, {(0, 0): "failed"}, details=details)
    (item,) = store.replications(run)
    assert (item["failure_kind"], item["failure_kpis"], item["stopped_at"]) == ("stalled", None, 4.0)
    (missing,) = ExperimentReport(store, run).missing()
    assert (missing.failure_kind, missing.stopped_at, missing.kpis) == ("stalled", 4.0, None)


def test_a_non_finite_kpi_of_a_failed_replication_is_left_out(store):
    """KPIs up to a failure may be infinite or NaN (a mean over an empty window, a time never reached): they are left
    out of ``Missing.kpis``, so the report stays plain JSON; the finite ones are kept."""
    kpis = {"shop/wip": 7.5, "shop/tp": math.inf, "shop/lead": -math.inf, "shop/util": math.nan}
    run, _ = build(store, {(0, 0): "failed"}, details={(0, 0): failure("deadlock", 30.0, kpis)})
    report = ExperimentReport(store, run)
    (missing,) = report.missing()
    assert missing.kpis == {"shop/wip": 7.5}
    document = report.to_dict()
    assert json.loads(json.dumps(document, allow_nan=False)) == document


def test_an_old_store_without_failure_details_reads_none(store):
    run, _ = build(
        store, {(0, 0): "failed", (0, 1): "failed"}, details={(0, 1): {"code": "child_error", "phase": "running"}}
    )
    for item in store.replications(run):
        assert (item["failure_kind"], item["failure_kpis"], item["stopped_at"]) == (None, None, None)
    report = ExperimentReport(store, run)
    assert [(item.failure_kind, item.stopped_at, item.kpis) for item in report.missing()] == [(None, None, None)] * 2
    assert [item.diagnosis for item in report.missing()] == [None, None]
    assert report.failures() == {}
    assert report.to_dict()["failures_by_kind"] == {}


def test_each_replication_lists_the_sha256_of_its_published_artifacts(store):
    """A replication with a result lists its artifacts with their ``sha256:`` hashes, the form of
    ``DemandTrace.sha256``; one without a result lists none."""
    trace, other = "a" * 64, "b" * 64
    outcomes = {(0, 0): {"shop/wip": 1.0}, (1, 0): {"shop/wip": 2.0}, (0, 1): {"shop/wip": 3.0}, (1, 1): "failed"}
    artifacts = {
        (0, 0): {"demand-trace.jsonl": trace, "out/log.txt": other},
        (1, 0): {"demand-trace.jsonl": trace},
        (0, 1): {"demand-trace.jsonl": other},
    }
    run, _ = build(store, outcomes, artifacts=artifacts)
    listed = {
        (item["configuration"], item["index"]): item["artifacts"]
        for item in ExperimentReport(store, run).to_dict()["replications"]
    }
    assert listed == {
        (0, 0): {"demand-trace.jsonl": "sha256:" + trace, "out/log.txt": "sha256:" + other},
        (1, 0): {"demand-trace.jsonl": "sha256:" + trace},
        (0, 1): {"demand-trace.jsonl": "sha256:" + other},
        (1, 1): {},
    }


def test_same_replications_says_whether_every_configuration_has_a_result_at_the_same_indices(store):
    run, _ = build(store, {(0, 0): {"shop/wip": 1.0}, (1, 0): {"shop/wip": 2.0}, (0, 1): "failed", (1, 1): "failed"})
    assert ExperimentReport(store, run).to_dict()["same_replications"] is True
    run, _ = build(store, {(0, 2): {"shop/wip": 1.0}, (1, 2): {"shop/wip": 2.0}, (0, 3): "failed", (1, 3): {}})
    assert ExperimentReport(store, run).to_dict()["same_replications"] is False


def test_a_replication_in_error_keeps_its_exception_type(store):
    """The child records the type of the exception a replication ended with; a store written before reads None."""
    details = {
        (0, 0): {"code": "child_error", "message": "'my bug on order order-6'", "exception": "KeyError"},
        (0, 1): {"code": "child_error", "message": "boom"},
    }
    run, _ = build(store, {(0, 0): "failed", (0, 1): "failed"}, details=details)
    assert [item["exception"] for item in store.replications(run)] == ["KeyError", None]
    report = ExperimentReport(store, run)
    assert [(item.error, item.exception) for item in report.missing()] == [
        ("'my bug on order order-6'", "KeyError"),
        ("boom", None),
    ]
    assert [item["exception"] for item in report.to_dict()["missing"]] == ["KeyError", None]


def test_the_artifacts_of_a_replication_are_bounded(store, monkeypatch):
    from simulatte.execution.command import _results_text
    from simulatte.experiments import results

    monkeypatch.setattr(results, "MAX_ARTIFACTS", 1)
    run, _ = build(store, {(0, 0): {"shop/wip": 1.0}}, artifacts={(0, 0): {"b.txt": "b" * 64, "a.txt": "a" * 64}})
    document = ExperimentReport(store, run).to_dict()
    (item,) = document["replications"]
    assert item["artifacts"] == {"a.txt": "sha256:" + "a" * 64} and item["artifacts_total"] == 2
    text = _results_text(document)
    assert "a.txt: the same in every configuration at each index" in text and "b.txt" not in text
    assert "artifacts_total in --json counts them all" in text
    run, _ = build(store, {(1, 0): {"shop/wip": 1.0}})  # a model that publishes nothing: no section
    assert "artifacts by replication index" not in _results_text(ExperimentReport(store, run).to_dict())


def test_the_text_names_the_indices_at_which_the_configurations_differ(store):
    from simulatte.execution.command import _results_text

    outcomes = {(0, 0): {"shop/wip": 1.0}, (1, 0): {"shop/wip": 2.0}, (0, 1): {"shop/wip": 1.0}, (1, 1): {}}
    artifacts = {
        (0, 0): {"demand-trace.jsonl": "a" * 64},
        (1, 0): {"demand-trace.jsonl": "b" * 64},
        (0, 1): {"demand-trace.jsonl": "c" * 64},
        (1, 1): {"demand-trace.jsonl": "c" * 64},
    }
    run, _ = build(store, outcomes, artifacts=artifacts)
    lines = _results_text(ExperimentReport(store, run).to_dict()).splitlines()
    assert "demand-trace.jsonl: differs between configurations at index 0" in lines
    assert [line.split()[:4] for line in lines if line.split()[:1] == ["0"]] == [
        ["0", "demand-trace.jsonl", "sha256:" + "a" * 64, "x=1/base"],
        ["0", "demand-trace.jsonl", "sha256:" + "b" * 64, "x=2/base"],
    ]


def test_the_verdict_over_a_cut_list_of_replications_says_so(store, monkeypatch):
    """Above ``MAX_LISTED`` replications the document lists the first only: the verdict is over the listed indices
    and a line says how many replications it covers."""
    from simulatte.execution.command import _results_text
    from simulatte.experiments import results

    monkeypatch.setattr(results, "MAX_LISTED", 2)
    outcomes = {(c, i): {"shop/wip": 1.0} for i in range(2) for c in range(2)}
    artifacts = {(c, i): {"demand-trace.jsonl": f"{i}" * 64} for c, i in outcomes}
    artifacts[1, 1] = {"demand-trace.jsonl": "f" * 64}  # differs at index 1, beyond the listed two
    run, _ = build(store, outcomes, artifacts=artifacts)
    text = _results_text(ExperimentReport(store, run).to_dict())
    assert "demand-trace.jsonl: the same in every configuration at each listed index" in text
    assert "the same in every configuration at each index" not in text
    assert "(over the first 2 of 4 replications; store.replication_artifacts(run_id) reads them all)" in text
