"""Determinism of the plant's runs (AC-47, R-05; design §9) and the lane checks on the reference scenarios.

- AC-47: SR-01 with and without a trace recorder, the plant's collectors attached in both, has the same digest, demand
  trace hash, decisions, KPIs and state of every named random stream; with and without the collectors, the same digest,
  trace hash and stream states.
- R-05: the digests of SR-01 and of SR-03A, each with its fixed demand, are pinned, and equal in fresh processes with
  different ``PYTHONHASHSEED`` values.
- The lane checks of ``PlantInvariants`` (plan 2's ``LaneMonitor`` checks, and W72's aisle check) hold on SR-01, SR-02
  and SR-03A with the test policies, where the junctions have capacity 2, the profile is kinematic and the vehicles
  park; the waits for a row, the rows held without a mission, the rest and make-way moves that ended where they
  started and the waits for an aisle zone are counted from events and pinned (the acceptance record's "After Task 47").
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    AgvRouted,
    AgvStateChanged,
    DecisionApplied,
    MissionConcluded,
    MissionRevoked,
    MissionStarted,
    MissionStateChanged,
    TrafficReleased,
    TrafficReserved,
    TrafficWaitStarted,
)
from simulatte.intralogistics.plant import Plant, build_plant, plant_environment
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.trace import Trace
from tests.intralogistics.lane_worlds import HELD_BOUND
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    SR03A_ROWS,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
    sr02_config,
    sr03a_config,
)
from tests.intralogistics.plant.test_sr01 import Recorded, run_sr01

ROOT = Path(__file__).resolve().parents[3]
STEPS = 100_000
"""The cap of SimPy steps of every run: SR-01 and SR-02 take about 4,400, SR-03A about 9,800."""

SCENARIOS: dict[str, tuple[Callable[[], PlantConfig], Sequence[Any]]] = {
    "SR-01": (sr01_config, SR01_ROWS),
    "SR-02": (sr02_config, SR01_ROWS),
    "SR-03A": (sr03a_config, SR03A_ROWS),
}
"""The reference scenarios run here, each with its configuration and its fixed demand (§16.1 for SR-01 and SR-02,
:data:`SR03A_ROWS` for SR-03A)."""

DIGESTS = {
    "SR-01": "c91b7eb3f01b64755605cb2c05824eaf66ec94e751d26ce7c85686b681577e68",
    "SR-03A": "7c85d7a6eb1c3fce52f2e19d8bb0543e0a65af409a52f7d88793a5d779011168",
}
"""The digests of SR-01 and SR-03A with ``test_controller`` (W77's aisle rule on) and their fixed demands, taken on
CPython 3.14 after W72's aisle zones (R-05: equal on every supported interpreter)."""


def streams(env: Environment) -> dict[str, Any]:
    """The state of every named random stream of `env` (``getstate()``), by name."""
    return {name: stream.getstate() for name, stream in sorted(env._streams.items())}


def build(name: str) -> Plant:
    """The scenario `name` of :data:`SCENARIOS` with ``test_controller`` and its fixed demand."""
    config_of, rows = SCENARIOS[name]
    config = config_of()
    env = plant_environment(config)
    return build_plant(env, config, controller=test_controller(config), demand=fixed_demand(orders_of(config, *rows)))


def ended(plant: Plant, steps: int) -> None:
    """The run reached its horizon, 3600, with no failure, within :data:`STEPS`."""
    env = plant.env
    assert env.now == plant.horizon == 3600.0 and env.failure is None and steps < STEPS


def bare_run(name: str) -> tuple[str, str, dict[str, Any]]:
    """The scenario `name` with the semantic digest as its only subscriber, to its horizon within :data:`STEPS`: its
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


# --- AC-47 ------------------------------------------------------------------------------------------------------------


def outcome(found: Recorded) -> tuple[str | None, str, dict[str, Any]]:
    """A run's digest, demand trace hash and stream states."""
    env = found.plant.env
    return env.fingerprint().digest, found.plant.demand_trace.sha256, streams(env)


def decisions(found: Recorded) -> list[tuple[float, str, str, tuple[str, ...]]]:
    """Every decision the run applied: instant, slot, kind and subjects."""
    return [(e.t, e.slot, e.decision, e.subjects) for e in found.events if isinstance(e, DecisionApplied)]


def test_ac47_a_subscriber_changes_nothing(tmp_path: Path) -> None:
    """AC-47, R-05 (design §9): SR-01 with ``test_controller`` and its fixed demand, run three times to 3600 within a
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
    assert reference[0] == DIGESTS["SR-01"]
    assert reference[1].startswith("sha256:") and "plant.line_choice" in reference[2]
    assert outcome(traced) == reference
    assert bare_run("SR-01") == reference

    assert decisions(traced) == decisions(plain) and len(decisions(plain)) == 96
    kpis = plain.plant.env.fingerprint().kpis
    assert traced.plant.env.fingerprint().kpis == kpis
    assert kpis["coordinator/orders_completed"] == 2.0 and kpis["coordinator/c_missions"] == 18.0
    trace = Trace.open(path)
    assert trace.fingerprint is not None
    assert (trace.fingerprint.digest, trace.fingerprint.kpis) == (reference[0], kpis)


_HASH_SEED_SCRIPT = """
import json, sys
from tests.intralogistics.plant.test_determinism import digests
print(json.dumps(digests(sys.argv[1:])))
"""


@pytest.mark.parametrize("name", sorted(DIGESTS))
def test_the_digest_is_pinned_and_equal_across_hash_seeds(name: str) -> None:
    """R-05 (design §9): the digest of SR-01 and of SR-03A with ``test_controller`` and their fixed demands, each run
    in two fresh processes with ``PYTHONHASHSEED`` 0 and 1, bounded by a cap of steps and checked to reach 3600 with no
    failure, equals the pinned one (the in-process runs of AC-47 and of the lane checks find it too)."""
    for hash_seed in ("0", "1"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT, name],
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
        assert completed.returncode == 0, completed.stderr
        assert json.loads(completed.stdout.splitlines()[-1]) == {name: DIGESTS[name]}, hash_seed


# --- the lane checks on the reference scenarios ----------------------------------------------------------------------


@dataclass
class LaneCounts:
    """Counts, from the run's events, of what the lane and aisle rules govern (plan 2's ``LaneMonitor`` measures, read
    the same way):

    - `row_waits`: ``traffic.wait_started`` whose resources include a row's zone that another vehicle holds (a claim
      onto a junction always carries the row's zone, so a wait counts only when the zone is held); holdings from
      ``traffic.reserved`` and ``traffic.released``;
    - `held`: episodes in which a vehicle with no mission in progress (from ``mission.started`` to its conclusion,
      revocation or give-up) is on a row's nodes (standing on one, or moving onto one, as ``PlantInvariants`` locates
      it), as ``(vehicle, zone, since, duration)``; plan 2 counts those longer than ``HELD_BOUND`` (ruling R4);
    - `returned`: by purpose, the rest and make-way moves (from their ``agv.routed``) that ended (the vehicle idle)
      without leaving the node they started from, as ``View.move_returned`` names them; `cut_short`: those that a
      mission or another move ended before the vehicle left that node;
    - `aisle_waits`: ``traffic.wait_started`` whose resources include an aisle zone, as the aisle gates count them, and
      `aisle_waits_held`: those whose aisle zone another vehicle holds.
    """

    plant: Plant
    lanes: dict[str, str] = field(default_factory=dict)  # row node id -> the row's zone id
    holders: dict[str, set[str]] = field(default_factory=dict)
    node: dict[str, str] = field(default_factory=dict)
    mission: dict[str, str | None] = field(default_factory=dict)
    moves: dict[str, tuple[str, str]] = field(default_factory=dict)  # vehicle -> purpose, origin node
    left: set[str] = field(default_factory=set)
    episodes: dict[str, tuple[str, float]] = field(default_factory=dict)
    held: list[tuple[str, str, float, float]] = field(default_factory=list)
    returned: Counter[str] = field(default_factory=Counter)
    cut_short: Counter[str] = field(default_factory=Counter)
    waits: int = 0
    row_waits: int = 0
    aisle_waits: int = 0
    aisle_waits_held: int = 0

    def __post_init__(self) -> None:
        self.vehicles = sorted(agv.id for fleet in self.plant.fleets.values() for agv in fleet.vehicles)
        self.aisles = set(self.plant.network.aisle_zones)
        self.plant.env.bus.subscribe(self, "*")

    def _held_by_another(self, resource: str, agv: str) -> bool:
        return bool(self.holders.get(resource, set()) - {agv})

    def _end_move(self, agv: str, *, ended: bool) -> None:
        move = self.moves.pop(agv, None)
        if move is not None and agv not in self.left:
            (self.returned if ended else self.cut_short)[move[0]] += 1
        self.left.discard(agv)

    def __call__(self, event: DomainEvent) -> None:
        if not self.lanes and self.plant.env.activated:
            self.lanes = {
                node.id: lane.zone.id for area in self.plant.areas for lane in area.lanes() for node in lane.nodes
            }
        if isinstance(event, TrafficReserved):
            for resource in event.resources:
                self.holders.setdefault(resource, set()).add(event.agv)
        elif isinstance(event, TrafficReleased):
            for resource in event.resources:
                self.holders.get(resource, set()).discard(event.agv)
        elif isinstance(event, TrafficWaitStarted):
            self.waits += 1
            zones = set(self.lanes.values())
            if any(r in zones and self._held_by_another(r, event.agv) for r in event.resources):
                self.row_waits += 1
            aisles = [r for r in event.resources if r in self.aisles]
            self.aisle_waits += bool(aisles)
            self.aisle_waits_held += any(self._held_by_another(r, event.agv) for r in aisles)
        elif isinstance(event, AgvMoveStarted):
            self.node[event.agv] = event.to_node
        elif isinstance(event, AgvMoveEnded):
            self.node[event.agv] = event.node
            move = self.moves.get(event.agv)
            if move is not None and event.node != move[1]:
                self.left.add(event.agv)
        elif isinstance(event, MissionStarted):
            self.mission[event.agv] = event.mission
            self._end_move(event.agv, ended=False)
        elif isinstance(event, MissionConcluded | MissionRevoked) or (
            isinstance(event, MissionStateChanged) and event.reason == "gave_up"
        ):
            if self.mission.get(event.agv) == event.mission:  # a revoked mission may be one still queued
                self.mission[event.agv] = None
        elif isinstance(event, AgvRouted) and event.reason in ("rest", "make_way", "charging"):
            self._end_move(event.agv, ended=False)
            if event.reason != "charging":
                self.moves[event.agv] = (event.reason, event.origin)
        elif isinstance(event, AgvStateChanged) and event.state == "IDLE" and event.agv in self.moves:
            self._end_move(event.agv, ended=True)
        self._episodes(float(event.t))

    def _episodes(self, t: float) -> None:
        for agv in self.vehicles:
            node = self.node.get(agv)
            zone = None if node is None or self.mission.get(agv) is not None else self.lanes.get(node)
            episode = self.episodes.get(agv)
            if episode is not None and episode[0] != zone:
                del self.episodes[agv]
                self.held.append((agv, episode[0], episode[1], t - episode[1]))
                episode = None
            if zone is not None and episode is None:
                self.episodes[agv] = (zone, t)

    def close(self, t: float) -> None:
        """End the open episodes at `t`, the end of the run."""
        for agv, (zone, since) in sorted(self.episodes.items()):
            self.held.append((agv, zone, since, t - since))
        self.episodes.clear()

    def summary(self) -> dict[str, Any]:
        """The counts the acceptance record lists."""
        return {
            "row_waits": self.row_waits,
            "held": len(self.held),
            "held_over_bound": sum(1 for *_, duration in self.held if duration > HELD_BOUND),
            "longest_hold": round(max((duration for *_, duration in self.held), default=0.0), 6),
            "returned": dict(self.returned),
            "cut_short": dict(self.cut_short),
            "aisle_waits": self.aisle_waits,
            "aisle_waits_held": self.aisle_waits_held,
            "waits": self.waits,
        }


LANE_COUNTS: dict[str, dict[str, Any]] = {
    "SR-01": {
        "row_waits": 0,
        "held": 30,
        "held_over_bound": 0,
        "longest_hold": 12.6,
        "returned": {},
        "cut_short": {},
        "aisle_waits": 0,
        "aisle_waits_held": 0,
        "waits": 0,
        "completed": 3,
    },
    "SR-02": {
        "row_waits": 0,
        "held": 30,
        "held_over_bound": 0,
        "longest_hold": 12.6,
        "returned": {},
        "cut_short": {},
        "aisle_waits": 0,
        "aisle_waits_held": 0,
        "waits": 0,
        "completed": 3,
    },
    "SR-03A": {
        "row_waits": 0,
        "held": 53,
        "held_over_bound": 0,
        "longest_hold": 13.8,
        "returned": {},
        "cut_short": {},
        "aisle_waits": 3,
        "aisle_waits_held": 3,
        "waits": 50,
        "completed": 7,
    },
}
"""What :class:`LaneCounts` finds on each scenario, and the orders complete by 3600 (`completed`)."""


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_the_lane_checks_hold_on_the_reference_scenarios(name: str) -> None:
    """SR-01, SR-02 and SR-03A with ``test_controller`` (``WaitOnly``, W77's aisle rule on) and their fixed demands run
    to 3600 within a cap of steps under ``PlantInvariants`` with the lane checks of plan 2's ``LaneMonitor`` (at most
    one vehicle on a row's nodes, a position holding a pallet entered only to pick it up, no wait for a row on its
    access node or junction, a row left by the side it was entered) and W72's aisle check (at most one vehicle in an
    aisle zone, companion G-38): no violation. The counts of :class:`LaneCounts` and the orders complete by 3600 are
    those recorded in the acceptance record ("After Task 47"); with the invariants and the counts subscribed, SR-01's
    and SR-03A's digests are the pinned ones."""
    plant = build(name)
    env = plant.env
    env.enable_digest()
    invariants = PlantInvariants(plant)
    assert invariants.lanes
    counts = LaneCounts(plant)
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
