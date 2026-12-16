"""Experiment results: per-configuration intervals and paired comparisons.

Observations are the replication-level KPI scalars of succeeded or reused replications;
samples inside a run are never read. Configuration labels, counts and the
``mixed_runtime`` flags come from :func:`simulatte.execution.scheduler.report`. Each listed
replication with a result also names the SHA-256 of every artifact it published: the
demand trace of a plant, for one, whose hash is the identity of the demand it faced.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math
from typing import Any

from simulatte.execution import scheduler
from simulatte.execution.store import RunStore
from simulatte.statistics import Estimate, Paired, bonferroni, paired, summarize

# Longest ``missing`` and ``replications`` lists a rendered document carries; ``*_total`` give the full counts.
MAX_LISTED = 1000
# Most artifacts a listed replication names, by path; its ``artifacts_total`` gives the full count.
MAX_ARTIFACTS = 100
_SUCCESS = ("succeeded", "reused")


@dataclass(frozen=True)
class Row:
    """One configuration and KPI: the estimate over the replications that reported it."""

    configuration: int
    label: str
    kpi: str
    estimate: Estimate
    n_succeeded: int

    def to_dict(self) -> dict[str, Any]:
        """Return the row as plain data.

        Returns:
            The row's fields, with the estimate as a dictionary.
        """
        return {
            "configuration": self.configuration,
            "label": self.label,
            "kpi": self.kpi,
            "n_succeeded": self.n_succeeded,
            "estimate": self.estimate.to_dict(),
        }


@dataclass(frozen=True)
class PairedRow:
    """One configuration against the baseline on one KPI (differences are configuration - baseline)."""

    configuration: int
    label: str
    kpi: str
    paired: Paired
    removed_by_failure: int  # indices where either side failed with a RunFailure

    def to_dict(self) -> dict[str, Any]:
        """Return the row as plain data, without the differences of each replication index.

        Returns:
            The row's fields, with the estimate of the differences as a dictionary.
        """
        # The per-index differences stay out of the document to keep it bounded.
        return {
            "configuration": self.configuration,
            "label": self.label,
            "kpi": self.kpi,
            "n": self.paired.n,
            "estimate": self.paired.estimate.to_dict(),
            "missing": self.paired.missing,
            "removed_by_failure": self.removed_by_failure,
        }


@dataclass(frozen=True)
class Missing:
    """A replication that has no result (failed, cancelled, lost, or not finished).

    ``failure_kind``, ``stopped_at``, ``kpis`` and ``diagnosis`` are set for a replication that failed with a
    :class:`~simulatte.failures.RunFailure`, and None for every other one.

    Attributes:
        configuration: The index of the configuration in the experiment's configurations, not its label.
        index: The replication index.
        status: The replication's state.
        attempt: The id of its last attempt, or None.
        failure_kind: The kind of the run failure.
        stopped_at: The instant of the failure.
        kpis: The KPIs over the window up to that instant; finite numbers only, so a KPI that is infinite or NaN
            at the failure (a mean over an empty window, for example) is left out and the report stays plain JSON.
        diagnosis: The failure's diagnosis, as ``Diagnosis.to_dict()``; None also for a store written by an older
            version.
        error: The message the last attempt ended with, the failure's or the text of an exception in the model;
            None when the attempt kept none.
        exception: The name of that exception's type (``KeyError``); None when the attempt reported none.
    """

    configuration: int
    index: int
    status: str
    attempt: str | None
    failure_kind: str | None
    stopped_at: float | None
    kpis: Mapping[str, float] | None
    diagnosis: Mapping[str, Any] | None = None
    error: str | None = None
    exception: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the entry as plain data.

        Returns:
            The entry's fields by name.
        """
        return {
            "configuration": self.configuration,
            "index": self.index,
            "status": self.status,
            "attempt": self.attempt,
            "failure_kind": self.failure_kind,
            "stopped_at": self.stopped_at,
            "kpis": None if self.kpis is None else dict(self.kpis),
            "diagnosis": None if self.diagnosis is None else dict(self.diagnosis),
            "error": self.error,
            "exception": self.exception,
        }


def _scalar(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _run_failure(item: Mapping[str, Any]) -> bool:
    """Whether the replication ended without a result because of a RunFailure."""
    return item["failure_kind"] is not None and item["status"] not in _SUCCESS


def _finite(values: Mapping[str, Any] | None) -> dict[str, float] | None:
    """The KPI scalars of a failed replication that are finite numbers, so the report stays plain JSON."""
    if values is None:
        return None
    return {name: float(value) for name, value in values.items() if _scalar(value)}


class ExperimentReport:
    """Statistics over the stored results of one experiment run.

    Args:
        store: The open run store of the project.
        run_id: The id of the run, as :func:`~simulatte.experiments.run` returns it.

    Raises:
        KeyError: The store has no run with this id.
    """

    def __init__(self, store: RunStore, run_id: str):
        self.run_id = run_id
        self._summary = scheduler.report(store, run_id)
        self._replications = store.replications(run_id)
        scalars = store.replication_kpis(run_id)
        self._artifacts = store.replication_artifacts(run_id)
        self._kpis = sorted({name for values in scalars.values() for name in values})
        # observations[configuration][kpi][index]: a KPI a replication did not report is simply absent.
        self._observations: list[dict[str, dict[int, float]]] = [{} for _ in self._summary["configurations"]]
        for (configuration, index), values in scalars.items():
            for name, value in values.items():
                if _scalar(value):
                    self._observations[configuration].setdefault(name, {})[index] = float(value)
        self._succeeded = [0] * len(self._observations)
        # The replication indices of each configuration that have a result, and those that ended with a RunFailure.
        self._with_result: list[set[int]] = [set() for _ in self._observations]
        self._run_failed: list[set[int]] = [set() for _ in self._observations]
        for item in self._replications:
            self._succeeded[item["configuration"]] += item["status"] in _SUCCESS
            if item["status"] in _SUCCESS:
                self._with_result[item["configuration"]].add(item["index"])
            if _run_failure(item):
                self._run_failed[item["configuration"]].add(item["index"])

    @property
    def status(self) -> str:
        return self._summary["status"]

    def _labels(self) -> list[str]:
        return [item["label"] for item in self._summary["configurations"]]

    def table(self, level: float, *, bonferroni: bool = False) -> list[Row]:
        """The estimate of each KPI in each configuration.

        Args:
            level: The confidence level of the intervals, for example 0.95.
            bonferroni: Whether to adjust the level for the number of rows, so that the intervals hold together.

        Returns:
            A row per configuration and KPI.
        """
        labels = self._labels()
        effective = self._level(level, len(labels) * len(self._kpis), bonferroni)
        return [
            Row(
                configuration,
                labels[configuration],
                kpi,
                summarize(self._observations[configuration].get(kpi, {}).values(), level=effective),
                self._succeeded[configuration],
            )
            for configuration in range(len(labels))
            for kpi in self._kpis
        ]

    def paired(self, baseline_label: str, level: float, *, bonferroni: bool = False) -> list[PairedRow]:
        """The difference of each other configuration from a baseline, paired by replication index.

        Args:
            baseline_label: The label of the baseline configuration.
            level: The confidence level of the intervals, for example 0.95.
            bonferroni: Whether to adjust the level for the number of comparisons.

        Returns:
            A row per other configuration and KPI; a difference is the configuration minus the baseline.
        """
        labels = self._labels()
        if baseline_label not in labels:
            raise ValueError(f"Unknown baseline {baseline_label!r}; configurations: {', '.join(labels)}")
        baseline = labels.index(baseline_label)
        others = [configuration for configuration in range(len(labels)) if configuration != baseline]
        effective = self._level(level, len(others) * len(self._kpis), bonferroni)
        rows = []
        for configuration in others:
            failed = self._run_failed[baseline] | self._run_failed[configuration]
            for kpi in self._kpis:
                pairs = paired(
                    self._observations[baseline].get(kpi, {}),
                    self._observations[configuration].get(kpi, {}),
                    level=effective,
                )
                rows.append(PairedRow(configuration, labels[configuration], kpi, pairs, len(failed)))
        return rows

    def missing(self) -> list[Missing]:
        """The replications without a result.

        Returns:
            One entry each, in dispatch order.
        """
        return [
            Missing(
                item["configuration"],
                item["index"],
                item["status"],
                item["attempt"],
                item["failure_kind"],
                item["stopped_at"],
                _finite(item["failure_kpis"]),
                item["failure_diagnosis"],
                item.get("error"),
                item.get("exception"),
            )
            for item in self._replications
            if item["status"] not in _SUCCESS
        ]

    def same_replications(self) -> bool:
        """Whether every configuration has a result at the same replication indices.

        Returns:
            True when the rows of every configuration are over the same replications.
        """
        return all(indices == self._with_result[0] for indices in self._with_result)

    def artifacts(self, configuration: int, index: int) -> dict[str, str]:
        """The files a replication published beside its result.

        Args:
            configuration: The index of the configuration.
            index: The index of the replication.

        Returns:
            ``{path: "sha256:<hex>"}``; empty for a replication without a result or that published none.
        """
        return {path: "sha256:" + digest for path, digest in self._artifacts.get((configuration, index), {}).items()}

    def failures(self) -> dict[str, int]:
        """The replications that failed with a ``RunFailure``, counted by kind.

        A replication that ended in any other error is missing but is not counted here.

        Returns:
            The counts by failure kind, kinds sorted.
        """
        counts: dict[str, int] = {}
        for item in self._replications:
            if _run_failure(item):
                counts[item["failure_kind"]] = counts.get(item["failure_kind"], 0) + 1
        return dict(sorted(counts.items()))

    @staticmethod
    def _level(level: float, m: int, adjust: bool) -> float:
        return bonferroni(level, max(m, 1)) if adjust else level

    def to_dict(
        self,
        level: float = 0.95,
        *,
        baseline: str | None = None,
        bonferroni: bool = False,
        configuration: int | None = None,
    ) -> dict[str, Any]:
        """The report as plain data.

        Args:
            level: The confidence level of the intervals, for example 0.95.
            baseline: The label of a baseline configuration; adds the paired comparisons.
            bonferroni: Whether to adjust the level for the number of intervals.
            configuration: List only this configuration's replications.

        Returns:
            The report. ``pointwise`` is False only when `bonferroni` adjusts the level; ``m`` and ``effective_level``
            describe the table's family of intervals, and ``paired_m`` and ``paired_effective_level`` that of the
            comparisons.
        """
        if configuration is not None and (
            type(configuration) is not int or not 0 <= configuration < len(self._observations)
        ):
            raise ValueError(f"configuration must be an index below {len(self._observations)}")
        rows = self.table(level, bonferroni=bonferroni)
        missing = self.missing()
        listed = [
            item for item in self._replications if configuration is None or item["configuration"] == configuration
        ]

        def entry(item: Mapping[str, Any]) -> dict[str, Any]:
            artifacts = self.artifacts(item["configuration"], item["index"])
            return {
                **{key: item[key] for key in ("configuration", "index", "status", "attempt")},
                "artifacts": dict(list(artifacts.items())[:MAX_ARTIFACTS]),
                "artifacts_total": len(artifacts),
            }

        document: dict[str, Any] = {
            "run_id": self.run_id,
            "name": self._summary["name"],
            "status": self.status,
            "level": level,
            "effective_level": self._level(level, len(rows), bonferroni),
            "pointwise": not bonferroni,
            "m": len(rows),
            "configurations": self._summary["configurations"],
            "rows": [row.to_dict() for row in rows],
            "missing": [item.to_dict() for item in missing[:MAX_LISTED]],
            "missing_total": len(missing),
            "failures_by_kind": self.failures(),
            "same_replications": self.same_replications(),
            # Dispatch order with attempt ids, so a client can open any committed replication, and the hashes of the
            # artifacts each published, so that a reader can check that two configurations faced the same demand.
            "replications": [entry(item) for item in listed[:MAX_LISTED]],
            "replications_total": len(listed),
        }
        if baseline is not None:
            comparisons = self.paired(baseline, level, bonferroni=bonferroni)
            document["baseline"] = baseline
            document["paired_m"] = len(comparisons)
            document["paired_effective_level"] = self._level(level, len(comparisons), bonferroni)
            document["paired"] = [item.to_dict() for item in comparisons]
        return document
