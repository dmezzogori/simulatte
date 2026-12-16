"""The model with every component of plan 2 (``examples/intralogistics_components.py``): a stand, a rack, a staging area
whose rows are lanes and a dock with trucks, three fleets under ``ReservationController`` with ``WaitOnly`` (design
§7, §9).

The example runs through ``runpy`` with its ``Environment`` replaced, in its own namespace, by one that attaches what a
test needs. The run holds the pallet invariants and replays its deltas after every event; its result does not depend on
the subscribers attached or on ``PYTHONHASHSEED``; its layout is a bundle 1.2 placed by ``layered-v3``; and no event
of its trace writes the rack's drawing geometry.
"""

from __future__ import annotations

import contextlib
import io
import os
import runpy
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from simulatte.environment import Environment
from simulatte.intralogistics import AGV, Fleet, FleetKPIs, Rack, TrafficKPIs
from simulatte.trace import ChunkLimits, Trace, TraceRecorder
from tests.intralogistics.pallet_support import PalletInvariants
from tests.intralogistics.traffic_support import FullReplay

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_components.py"

PINNED_LAYOUT = (
    "48bf9421354b7294ba8c265e35d4a2a8f15fcd362e4b9a4f7eed64531585f995",
    "60c90711c6082a04687e045e9b8b7eb0f16ad5fc9d19a61358455fcff7b0acf4",
    "a50ba310b78f2b9397038c39876acf596ccc4a3e62a1240edc4e3436fc9d7841",
)
"""The physical, full and layers hashes of the example's layout bundle."""


@dataclass
class Run:
    env: Environment
    report: str


def run(attach: Callable[[Environment], object] = lambda env: None, **options: Any) -> Run:
    """Run the example's ``main`` in an environment built with `options`, after `attach` has subscribed to it."""
    made: list[Environment] = []

    class Attached(Environment):
        def __init__(self, **_: Any) -> None:  # the script's own seed is replaced by the options
            super().__init__(**options)
            attach(self)
            made.append(self)

    main = runpy.run_path(str(EXAMPLE), run_name="__headless__")["main"]
    main.__globals__["Environment"] = Attached  # run_path returns a copy of the globals; main holds the module's own
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        main()
    (env,) = made
    return Run(env, out.getvalue())


def final_state(env: Environment) -> dict[str, Any]:
    """The live entities' snapshots, every vehicle's time in each state, and the clock."""
    vehicles = sorted((e for e in env.entities.live() if isinstance(e, AGV)), key=lambda agv: agv.id)
    return {
        "now": env.now,
        "entities": env.entities.snapshot(),
        "times": {agv.id: dict(agv.time_allocation()) for agv in vehicles},
    }


def test_pallet_invariants_and_full_replay_hold_after_every_event() -> None:
    checks: dict[str, Any] = {}

    def attach(env: Environment) -> None:
        checks["replay"] = FullReplay(env)
        checks["invariants"] = PalletInvariants(env)

    result = run(attach)
    assert "Failures:        none" in result.report
    assert checks["invariants"].checked == len(checks["replay"].events) > 10_000


def everything(path: Path) -> Callable[[Environment], None]:
    """Every subscriber: the digest, a full trace in small chunks, fleet and traffic KPIs of every fleet, the pallet
    invariants and the full replay (the environment also logs at ``DEBUG`` to a file, with ``debug=True``)."""

    def attach(env: Environment) -> None:
        env.enable_digest()
        TraceRecorder(env, path / "run.simtrace", chunk_limits=ChunkLimits(max_events=50))
        PalletInvariants(env)
        FullReplay(env)

        def collectors() -> None:
            for fleet in (e for e in env.entities.live() if isinstance(e, Fleet)):
                FleetKPIs(fleet).attach(env)
                TrafficKPIs(fleet).attach(env)

        env.on_activate(collectors)

    return attach


def test_the_digest_and_the_final_state_do_not_depend_on_the_subscribers(tmp_path: Path) -> None:
    bare = run()
    digest = run(lambda env: env.enable_digest())
    observed = run(everything(tmp_path), debug=True, log_level="DEBUG", log_file=tmp_path / "run.log")
    assert bare.report == digest.report == observed.report
    assert "Failures:        none" in bare.report
    assert final_state(bare.env) == final_state(digest.env) == final_state(observed.env)
    assert digest.env.fingerprint().digest == observed.env.fingerprint().digest is not None
    assert Trace.open(tmp_path / "run.simtrace").verify() is True


_HASH_SEED_SCRIPT = """
import runpy, sys
import simulatte.environment

made = []


class Digested(simulatte.environment.Environment):
    def __init__(self, **_):  # the script's own seed is left out, as in `run`
        super().__init__()
        self.enable_digest()
        made.append(self)


main = runpy.run_path(sys.argv[1], run_name="__headless__")["main"]
main.__globals__["Environment"] = Digested
main()
bundle = made[0].layout.prepare().bundle
print("LAYOUT", bundle.physical_hash, bundle.full_hash, bundle.layers_hash)
print("DIGEST", made[0].fingerprint().digest)
"""


def test_the_digest_and_the_layout_hashes_are_the_same_in_fresh_processes_with_different_hash_seeds() -> None:
    expected = run(lambda env: env.enable_digest()).env.fingerprint().digest
    for hash_seed in ("0", "1"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT, str(EXAMPLE)],
            cwd=EXAMPLE.parents[1],
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        *_, layout, digest = completed.stdout.splitlines()
        assert digest == f"DIGEST {expected}", hash_seed
        assert tuple(layout.split()[1:]) == PINNED_LAYOUT, hash_seed


def test_the_layout_is_a_bundle_1_2_placed_by_layered_v3_with_pinned_hashes() -> None:
    bundle = run().env.layout.prepare().bundle
    assert (
        bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == bundle["auto"]["algorithm"] == "layered-v3"
    )
    kinds = {name: dict(target)["kind"] for name, target in bundle["targets"].items()}
    assert {kinds[name] for name in ("Line output", "Rack", "Staging", "Dock")} == {
        "stand",
        "rack",
        "staging_area",
        "dock",
    }
    assert not any(kind == "truck" for kind in kinds.values())
    assert (bundle.physical_hash, bundle.full_hash, bundle.layers_hash) == PINNED_LAYOUT


def test_no_event_touches_the_drawing_geometry(tmp_path: Path) -> None:
    path = tmp_path / "components.simtrace"
    result = run(lambda env: TraceRecorder(env, path))
    (rack,) = (e for e in result.env.entities.live() if isinstance(e, Rack))
    trace = Trace.open(path)
    geometry = {"bay_width": 1.25, "depth": 1.2, "aisle_width": 3.0}
    initial = trace.state_at(trace.cursor_range[0])[rack.id]  # ty: ignore[not-subscriptable]
    assert {field: initial[field] for field in geometry} == geometry
    touched = [
        (event.seq, op) for event in trace.events() for op in event.deltas if op[1] == rack.id and op[2] in geometry
    ]
    assert touched == []
    assert sum(1 for _ in trace.events()) > 10_000
