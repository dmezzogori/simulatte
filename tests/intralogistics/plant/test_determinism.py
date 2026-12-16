"""Determinism of the plant's runs and the lane checks on the reference plants.

- Observers change nothing: the small reference plant (``sr01_config()``) with and without a trace recorder, the
  plant's collectors attached in both, has the same digest, demand trace hash, decisions, KPIs and state of every named
  random stream; with and without the collectors, the same digest, trace hash and stream states.
- The digests of the small reference plant and of the transverse plant (``sr03a_config()``), each with its fixed
  demand, are pinned, and equal in fresh processes with different ``PYTHONHASHSEED`` values.
- The lane checks of ``PlantInvariants`` (those of ``LaneMonitor``, and the aisle check) hold on the small reference
  plant, the small plant with batteries (``sr02_config()``) and the transverse plant with the test policies, where the
  junctions have capacity 2, the profile is kinematic and the vehicles park; the waits for a row, the rows held
  without a mission, the rest and make-way moves that ended where they started and the waits for an aisle zone are
  counted from events and pinned.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.events import AgvRouted, DecisionApplied, TrafficWaitStarted
from simulatte.intralogistics.plant import Plant, build_plant, plant_environment
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.events import OrderIssued, OrderLoaded, OrderStaged, TruckYardArrived
from simulatte.trace import Trace, TraceRecorder
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    SR03A_ROWS,
    LaneCounts,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
    sr02_config,
    sr03a_config,
)
from tests.intralogistics.pallet_support import builder_type, line_world
from tests.intralogistics.plant.test_sr01 import Recorded, run_sr01
from tests.intralogistics.test_stock_slots import giving_up, reserving, source_pallets

ROOT = Path(__file__).resolve().parents[3]
STEPS = 100_000
"""The cap of SimPy steps of every run: the two small plants take about 4,400, the transverse plant about 9,300."""

PLANTS: dict[str, tuple[Callable[[], PlantConfig], Sequence[Any]]] = {
    "sr01": (sr01_config, SR01_ROWS),
    "sr02": (sr02_config, SR01_ROWS),
    "sr03a": (sr03a_config, SR03A_ROWS),
}
"""The reference plants run here, each with its configuration and its fixed demand (:data:`SR01_ROWS` for the two
small plants, :data:`SR03A_ROWS` for the transverse plant)."""

DIGESTS = {
    "sr01": "ba081d6e84517735584a484c787d13d9c9b1c8e278ed550a4050e9c16037782d",
    "sr03a": "ba09e1c8a163ef915b8b9f3b45248823be7c1df0c90fddcc4ccd1422d6af6b6e",
}
"""The digests of the small reference plant and the transverse plant with ``test_controller`` (its aisle rule on) and
their fixed demands, equal on every supported interpreter."""


def streams(env: Environment) -> dict[str, Any]:
    """The state of every named random stream of `env` (``getstate()``), by name."""
    return {name: stream.getstate() for name, stream in sorted(env._streams.items())}


def build(name: str) -> Plant:
    """The plant `name` of :data:`PLANTS` with ``test_controller`` and its fixed demand."""
    config_of, rows = PLANTS[name]
    config = config_of()
    env = plant_environment(config)
    return build_plant(env, config, controller=test_controller(config), demand=fixed_demand(orders_of(config, *rows)))


def ended(plant: Plant, steps: int) -> None:
    """The run reached its horizon, 3600, with no failure, within :data:`STEPS`."""
    env = plant.env
    assert env.now == plant.horizon == 3600.0 and env.failure is None and steps < STEPS


def bare_run(name: str) -> tuple[str, str, dict[str, Any]]:
    """The plant `name` with the semantic digest as its only subscriber, to its horizon within :data:`STEPS`: its
    digest, its demand trace's hash and its streams' states."""
    plant = build(name)
    env = plant.env
    env.enable_digest()
    ended(plant, checked_run(plant, steps=STEPS)())
    digest = env.fingerprint().digest
    assert digest is not None
    return digest, plant.demand_trace.sha256, streams(env)


def digests(names: Sequence[str]) -> dict[str, str]:
    """The digests of :func:`bare_run` for `names`: what a fresh process prints."""
    return {name: bare_run(name)[0] for name in names}


# --- Observers change nothing -----------------------------------------------------------------------------------------


def outcome(found: Recorded) -> tuple[str | None, str, dict[str, Any]]:
    """A run's digest, demand trace hash and stream states."""
    env = found.plant.env
    return env.fingerprint().digest, found.plant.demand_trace.sha256, streams(env)


def decisions(found: Recorded) -> list[tuple[float, str, str, tuple[str, ...]]]:
    """Every decision the run applied: instant, slot, kind and subjects."""
    return [(e.t, e.slot, e.decision, e.subjects) for e in found.events if isinstance(e, DecisionApplied)]


def test_a_subscriber_changes_nothing(tmp_path: Path) -> None:
    """The small reference plant with ``test_controller`` and its fixed demand, run three times to 3600 within a
    cap of steps: with a full trace recorder and the plant's KPIs (``attach_kpis``), with the KPIs and the digest
    alone, and with the digest as its only subscriber (no collector, no ``PlantInvariants``). The three have the same
    digest, the pinned one, the same demand trace hash and the same state of every named stream; the first two apply
    the same decisions and give the same KPIs, which the trace records with the digest."""
    path = tmp_path / "sr01.simtrace"
    traced = run_sr01(path, kpis=True)
    plain = run_sr01(kpis=True, digest=True)
    for found in (traced, plain):
        ended(found.plant, found.steps)
        assert found.invariants.checked == len(found.events) and not any(isinstance(e, RunFailed) for e in found.events)
    reference = outcome(plain)
    assert reference[0] == DIGESTS["sr01"]
    assert reference[1].startswith("sha256:") and "plant.line_choice" in reference[2]
    assert outcome(traced) == reference
    assert bare_run("sr01") == reference

    assert decisions(traced) == decisions(plain) and len(decisions(plain)) == 96
    kpis = plain.plant.env.fingerprint().kpis
    assert traced.plant.env.fingerprint().kpis == kpis
    assert kpis["coordinator/orders_due_completed"] == 2.0 and kpis["coordinator/c_missions"] == 18.0
    trace = Trace.open(path)
    assert trace.fingerprint is not None
    assert (trace.fingerprint.digest, trace.fingerprint.kpis) == (reference[0], kpis)


def final_state(plant: Plant) -> dict[str, Any]:
    """What a plant run ends in, read from the model alone: the time, every live entity's state (the coordinator's yard
    and open orders among them), each order's instants and the state of every named stream."""
    env = plant.env
    return {
        "now": env.now,
        "entities": env.entities.snapshot(),
        "orders": [(o.id, o.actual_arrival, o.entered_at, o.loading_end) for o in plant.orders()],
        "streams": streams(env),
    }


def test_a_run_with_no_subscriber_records_what_a_traced_run_records(tmp_path: Path) -> None:
    """Observers never change results (``tests/core/test_invariance.py`` for the production builders): the transverse
    plant with no subscriber of domain events, so no event is built, ends in the same state as with a full trace
    recorder, the coordinator's recorded yard and orders included, and the trace replays to that state."""
    plain = build("sr03a")
    env = plain.env
    run = checked_run(plain, steps=STEPS)
    # activated: nothing listens to order.staged, order.loaded or the plant's other events, so none is built
    assert not any(env.wants(cls) for cls in (OrderStaged, OrderLoaded, OrderIssued, TruckYardArrived))
    ended(plain, run())
    traced = build("sr03a")
    path = tmp_path / "sr03a.simtrace"
    TraceRecorder(traced.env, path)
    ended(traced, checked_run(traced, steps=STEPS)())
    traced.env.close()
    reference = final_state(plain)
    assert reference["entities"]["coordinator"]["completed"] > 0
    assert final_state(traced) == reference
    trace = Trace.open(path)
    assert trace.verify() is True
    end = trace.cursor_range
    assert end is not None and trace.state_at(end[1]) == reference["entities"]


_HASH_SEED_SCRIPT = """
import json, sys
from tests.intralogistics.plant.test_determinism import digests
print(json.dumps(digests(sys.argv[1:])))
"""


@pytest.mark.timeout(240)  # about 2 s with its two fresh processes; each is bounded by 50 s
@pytest.mark.parametrize("name", sorted(DIGESTS))
def test_the_digest_is_pinned_and_equal_across_hash_seeds(name: str) -> None:
    """The digest of the small reference plant and of the transverse plant with ``test_controller`` and their fixed
    demands, each run
    in two fresh processes with ``PYTHONHASHSEED`` 0 and 1, bounded by a cap of steps and checked to reach 3600 with no
    failure, equals the pinned one (the in-process runs of the tests beside this one find it too)."""
    for hash_seed in ("0", "1"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT, name],
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=False,
            timeout=50,  # under the suite's 60 s per test
        )
        assert completed.returncode == 0, completed.stderr
        assert json.loads(completed.stdout.splitlines()[-1]) == {name: DIGESTS[name]}, hash_seed


# --- the lane checks on the reference plants -------------------------------------------------------------------------


LANE_COUNTS: dict[str, dict[str, Any]] = {
    "sr01": {
        "row_waits": 0,
        "held": 5,
        "held_over_bound": 0,
        "longest_hold": 12.6,
        "returned": {},
        "cut_short": {},
        "open": {},
        "open_at_start": {},
        "aisle_waits": 0,
        "aisle_waits_held": 0,
        "waits": 0,
        "completed": 3,
    },
    "sr02": {
        "row_waits": 0,
        "held": 5,
        "held_over_bound": 0,
        "longest_hold": 12.6,
        "returned": {},
        "cut_short": {},
        "open": {},
        "open_at_start": {},
        "aisle_waits": 0,
        "aisle_waits_held": 0,
        "waits": 0,
        "completed": 3,
    },
    "sr03a": {
        "row_waits": 0,
        "held": 52,
        "held_over_bound": 0,
        "longest_hold": 13.8,
        "returned": {},
        "cut_short": {},
        "open": {"rest": 2},
        "open_at_start": {"rest": 2},
        "aisle_waits": 3,
        "aisle_waits_held": 3,
        "waits": 50,
        "completed": 7,
    },
}
"""What :class:`LaneCounts` finds on each plant, and the orders complete by 3600 (`completed`). The transverse plant's
two open
rest moves are AB-1's and AB-2's, sent at 3599.7 from the rows where their B missions concluded and still on their first
arc at the horizon."""


@pytest.mark.parametrize("name", sorted(PLANTS))
def test_the_lane_checks_hold_on_the_reference_plants(name: str) -> None:
    """The three plants of :data:`PLANTS` with ``test_controller`` (``WaitOnly``, its aisle rule on) and their fixed
    demands run to 3600 within a cap of steps under ``PlantInvariants`` with the lane checks of ``LaneMonitor`` (at
    most one vehicle on a row's nodes, a position holding a pallet entered only to pick it up, no wait for a row on its
    access node or junction, a row left by the side it was entered) and the aisle check (at most one vehicle in an
    aisle zone): no violation. The counts of :class:`LaneCounts` and the orders complete by 3600 are pinned in
    :data:`LANE_COUNTS`; with the invariants and the counts subscribed, the digests are the pinned ones."""
    plant = build(name)
    env = plant.env
    env.enable_digest()
    invariants = PlantInvariants(plant)
    assert invariants.lanes
    counts = LaneCounts.of(plant)
    events: list[DomainEvent] = []
    env.bus.subscribe(events.append, "*")
    steps = checked_run(plant, steps=STEPS)()
    ended(plant, steps)
    assert invariants.checked == len(events) and not any(isinstance(e, RunFailed) for e in events)
    counts.close(float(env.now))
    found = counts.summary() | {"completed": sum(1 for order in plant.orders() if order.completed)}
    assert found == LANE_COUNTS[name]
    if name in DIGESTS:
        assert env.fingerprint().digest == DIGESTS[name]


def test_the_lane_counts_find_moves_that_ended_where_they_started() -> None:
    """:class:`LaneCounts` on the scripted line of ``View.move_returned``'s test (``test_stock_slots.py``), whose
    traffic controller gives up every claim at time 0: ``vehicle-1``'s rest move, given up at once, ended where it
    started and is the one returned move. ``vehicle-0``'s rest move and ``vehicle-1``'s make-way move, each cut short
    by a mission before it travels, take no route (no ``agv.routed``) and are not counted, as ``View.move_returned``
    answers None for them. Under a ``ReservationController``, with ``vehicle-1`` standing on ``N2``, ``vehicle-0``'s
    rest move to ``N3`` waits on ``N1``: closed then, it is open at its start; given a mission instead, it is cut short
    at its start. Its row waits are counted in
    ``test_intake.py::test_the_plant_invariants_hold_through_lane_traffic``."""
    w = line_world(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        agv_type=builder_type(length=0.0),
        controller=giving_up(),
    )
    counts = LaneCounts(w.env, w.agvs)
    routed: list[AgvRouted] = []
    w.env.bus.subscribe(routed.append, (AgvRouted,))
    fleet, first, second = w.fleet, *source_pallets(w)
    v0, v1 = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    fleet.send(v0, w.nodes["N3"], "rest")
    fleet.assign(first, w.sink.positions[0], v0)  # cuts the move short before it travels
    while fleet.current(v0) is None:
        w.env.step()
    fleet.send(v1, w.nodes["N3"], "rest")
    while fleet.busy(v1):
        w.env.step()
    assert fleet.move_returned(v1) == "rest"
    fleet.send(v1, w.nodes["N3"], "make_way")
    fleet.assign(second, w.sink.positions[1], v1)  # and cut short
    while fleet.current(v1) is None:
        w.env.step()
    counts.close(float(w.env.now))
    found = counts.summary()
    moves = [(e.agv, e.reason) for e in routed if e.reason in ("rest", "make_way")]
    assert moves == [("vehicle-1", "rest")]
    assert (found["returned"], found["cut_short"]) == ({"rest": 1}, {})
    assert (found["open"], found["open_at_start"], found["held"], found["row_waits"]) == ({}, {}, 0, 0)

    for assigned in (False, True):
        w = line_world(
            vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
            agv_type=builder_type(length=0.0),
            controller=reserving(),
        )
        counts = LaneCounts(w.env, w.agvs)
        waits: list[TrafficWaitStarted] = []
        w.env.bus.subscribe(waits.append, (TrafficWaitStarted,))
        agv = w.agvs["vehicle-0"]
        w.fleet.send(agv, w.nodes["N3"], "rest")
        while not waits:
            w.env.step()
        assert (w.env.now, agv.current_node) == (0.0, w.nodes["N1"])
        if assigned:
            w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], agv)
            w.env.run(until=1.0)
        counts.close(float(w.env.now))
        found = counts.summary()
        assert (found["returned"], found["cut_short"], found["open"], found["open_at_start"]) == (
            ({}, {"rest": 1}, {}, {}) if assigned else ({}, {}, {"rest": 1}, {"rest": 1})
        )
