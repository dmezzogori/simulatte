"""Generate the viewer's Python/TypeScript parity data without changing released fixtures.

``viewer_1_2.simtrace`` is a recording of the same run in trace format 1.2, without a layout and without a scalar. It
is committed once and never regenerated; only its expected JSON is.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from generate import PROVENANCE, build_cell_ops, fixed_volatile_metadata, plain

from simulatte import Environment, Trace, TraceRecorder
from simulatte.kpi import KPI, Collector
from simulatte.trace import ChunkLimits

VIEWER = Path(__file__).parent / "viewer"


class Values(Collector):
    kpis = (
        KPI("level", unit="items", kind=("series",), interpolation="linear", missing="hold"),
        KPI("average", unit="items"),
    )


def generate(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "viewer.simtrace"
    with fixed_volatile_metadata():
        env = Environment(seed=31, provenance=PROVENANCE)
        recorder = TraceRecorder(env, path, chunk_limits=ChunkLimits(max_events=3, max_latency_s=float("inf")))
        build_cell_ops(env)
        values = Values(env.entities.get("first")).attach(env)
        env.info("Preparation </script> & <img src=x>")
        env.activate()
        values.sample("level", 0)
        env.run(until=5)
        values.sample("level", 2)
        values.sample("level", 3)
        values.observe("average", 2)
        values.observe("average", 3)
        env.info("Same-time observer")
        env.run(until=10)
        values.sample("level", float("nan"))
        env.run(until=15)
        values.sample("level", 9)
        env.run()
        env.info("Last observer, after retirement")
        recorder.close()
    for recording in (path, VIEWER / "viewer_1_2.simtrace"):
        text = json.dumps(expected_document(recording), indent=2, sort_keys=True) + "\n"
        (destination / f"{recording.stem}.expected.json").write_text(text)


def expected_document(path: Path) -> dict[str, Any]:
    """What the reference reader finds in the trace at `path`: events, KPIs and the state at every event."""
    trace = Trace.open(path)
    trace.check()
    assert trace.verify()
    events = sorted([*trace.events(), *trace.observer_events()], key=lambda e: (e.t, e.seq))
    bounds = trace.cursor_range
    assert bounds is not None
    return {
        "events": [[e.t, e.seq, e.type] for e in events],
        "prelude": [[e.t, e.seq, e.type] for e in trace.observer_events(prelude=True)],
        "display": plain(trace.kpi_series_display),
        "declarations": plain(trace.kpi_declarations),
        "scalars": plain(trace.kpis()),
        "samples": plain(trace.kpi_series()),
        "states": [
            {"cursor": [e.t, e.seq], "state": plain(trace.state_at(min((e.t, e.seq), bounds[1])))} for e in events
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Regenerate the viewer's trace fixture.")
    parser.add_argument("--out", type=Path, default=VIEWER, help="output directory")
    generate(parser.parse_args().out)
