"""SR-01, SR-02 and SR-03A with the named reference policies (plan 4, Task 57; companion §16; design W85, W86, W88;
P4-D15, P4-D16, P4-D18; the acceptance record's "Scenario runs").

Every run uses ``plant_controller`` with registry names only (``named_controller(config,
area_assignment="AssignAtRelease")``: SR-01's names, and ``ThresholdThenFull`` for SR-02's active battery; each run's
values were derived by hand or measured under ``AssignAtRelease``, which these pinned runs name explicitly, W96) and
``builtin_demand(composer=FixedComposer())``, with ``PlantInvariants`` after every event (and so, under
``congestion``, plan 3's lane checks and W72's aisle check). The
missions slots of SR-02 and SR-03A are Task 56's recording subclasses (``Checked``, ``CheckedC``), which decide as the
registry's classes do and record each question.

- AC-55: SR-01's order 1 against the chronology derived by hand with W88's reservation
  (``fixtures/sr01_order1_named_chronology.json``; the acceptance record's "SR-01 order 1 chronology with named
  policies, reading R (reservation)"), by plan 3's comparison with rack positions compared by (rack, vertical, level)
  (P4-D15); order 1's KPIs from a second run to :data:`KPI_HORIZON`.
- SR-02 to its horizon: AC-48's facts again, and the first A mission confirmed at ``A-1``'s ``charging.left``.
- AC-53: SR-03A (seed 20261129) under ``WaitOnly`` with an order every 300 s.
- The SR-02 and AC-53 runs, made with the recording slots, have the digests of the names-only runs (:data:`DIGESTS`).
- R-05: the digests of the three runs pinned and equal with and without a recorder and every collector, and in fresh
  processes with different ``PYTHONHASHSEED``; a fourth run with drawn demand equal across processes, not pinned (W53).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    ChargingEnded,
    ChargingLeft,
    ChargingReserved,
    ChargingStarted,
    DecisionApplied,
    MissionConfirmed,
    MissionStarted,
    ParkingLeft,
    TrafficWaitStarted,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.plant import (
    Plant,
    PlantCollectors,
    build_plant,
    builtin_demand,
    mission_type,
    plant_environment,
    prepare_demand,
)
from simulatte.intralogistics.plant.config import Dist, PlantConfig
from simulatte.intralogistics.plant.control import PlantController
from simulatte.intralogistics.plant.demand import DemandFactory
from simulatte.trace import Trace, TraceRecorder
from tests.intralogistics.plant.support import (
    FixedComposer,
    PlantInvariants,
    approx,
    checked_run,
    named_controller,
    sr01_config,
    sr02_config,
    sr03a_config,
)
from tests.intralogistics.plant.test_chronology import (
    KPI_HORIZON,
    assert_run_kpis,
    assert_window_kpis,
    compare,
    expected_kpis,
)
from tests.intralogistics.plant.test_determinism import streams
from tests.intralogistics.plant.test_generator import ac31_config
from tests.intralogistics.plant.test_reference_missions import Checked, CheckedC
from tests.intralogistics.plant.test_sr01 import STEPS, Recorded, run_sr01

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).parent / "fixtures" / "sr01_order1_named_chronology.json"


def sr03a_d_config() -> PlantConfig:
    """SR-03A with an order every 300 s (Task 57, amended 2026-12-07): ``sr03a_config()`` with
    ``demand.order_interarrival_time`` constant 300 s, under which the built-in generator issues eleven orders, from 300
    to 3300 s (``sr03a_config()`` inherits SR-01's 600 s)."""
    return sr03a_config().replace("demand.order_interarrival_time", Dist.constant(300))


def drawn_config() -> PlantConfig:
    """The plant of ``examples/plant_reference.py`` as the stage's amendment names it (AC-31's plant,
    ``test_generator.ac31_config``): SR-01 with 12 SKUs, code shares 0.2, 0.3, 0.5, pallet shares 0.5, 0.3, 0.2, four
    profiles, degrees 1 to 2, simplified mode at 45 %, ``Q`` 6, interarrival exponential(600), its profiles constructed
    and calibrated (``prepare_demand``). Its lead time is SR-01's constant 1200 s, equal to ``k``."""
    return prepare_demand(ac31_config()).config


SCENARIOS: dict[str, tuple[Callable[[], PlantConfig], Callable[[], DemandFactory]]] = {
    "SR-01": (sr01_config, lambda: builtin_demand(composer=FixedComposer())),
    "SR-02": (sr02_config, lambda: builtin_demand(composer=FixedComposer())),
    "SR-03A": (sr03a_d_config, lambda: builtin_demand(composer=FixedComposer())),
    "drawn": (drawn_config, builtin_demand),
}
"""The four runs of R-05 (Task 57): SR-01, SR-02 and SR-03A with their fixed demand, and SR-01 with drawn demand
(:func:`drawn_config`), each with the named policies."""

DIGESTS = {
    "SR-01": "fa06488ca1b8e0e40364ae10250e1fae92f18f4527dc211b2058ba3a6bb378a5",
    "SR-02": "7fce1a8f14bdfa1e40288cb52e356cd93281b28d72d0b78b11b375c0f2d0700b",
    "SR-03A": "49d11a0579e1de6745b0410c64e3e34dc0d9189e873bd0553fc7821ce75fee5c",
}
"""The digests of the three fixed-demand runs with the named policies, taken on CPython 3.14, again after W100's
recorded yard and orders (R-05: equal on every supported interpreter). The drawn run's is not pinned: its demand is
drawn (W53)."""


@dataclass
class Named:
    """One run of a scenario with the named policies: the plant, its invariants (None when left out), the steps, every
    event, the missions by id, the collectors when attached, and what `before` recorded."""

    plant: Plant
    invariants: PlantInvariants | None
    steps: int = 0
    events: list[DomainEvent] = field(default_factory=list)
    missions: dict[str, Mission] = field(default_factory=dict)
    collectors: PlantCollectors | None = None
    noted: dict[str, Any] = field(default_factory=dict)


def run_named(
    name: str,
    *,
    controller: PlantController | None = None,
    trace: Path | None = None,
    kpis: bool = False,
    digest: bool = False,
    invariants: bool = True,
    record: bool = True,
    before: Callable[[Named], None] | None = None,
) -> Named:
    """The scenario `name` of :data:`SCENARIOS` with `controller` (by default ``named_controller(config,
    area_assignment="AssignAtRelease")``, W96) and its
    demand, to its horizon within :data:`STEPS`; ``PlantInvariants`` after every event unless `invariants` is false;
    with `trace` a full trace recorded there and closed, with `kpis` the plant's KPIs attached, with `digest` the
    semantic digest enabled; with `record` every event and confirmed mission kept; `before` is called with the run
    before it starts."""
    config_of, demand_of = SCENARIOS[name]
    config = config_of()
    env = plant_environment(config)
    controller = named_controller(config, area_assignment="AssignAtRelease") if controller is None else controller
    plant = build_plant(env, config, controller=controller, demand=demand_of())
    if digest:
        env.enable_digest()
    if trace is not None:
        TraceRecorder(env, trace)
    found = Named(plant, PlantInvariants(plant) if invariants else None)
    if kpis:
        found.collectors = plant.attach_kpis()
    if record:
        vehicles = {agv.id: agv for fleet in plant.fleets.values() for agv in fleet.vehicles}

        def confirmed(event: MissionConfirmed) -> None:
            found.missions[event.mission] = next(m for m in vehicles[event.agv].queue if m.id == event.mission)

        env.bus.subscribe(confirmed, (MissionConfirmed,))
        env.bus.subscribe(found.events.append, "*")
    if before is not None:
        before(found)
    found.steps = checked_run(plant, steps=STEPS)()
    if trace is not None:
        env.close()
    return found


def ran_to_the_horizon(found: Named | Recorded) -> None:
    """The run reached 3600 with no failure, within :data:`STEPS`, its invariants checked after every event."""
    plant = found.plant
    env = plant.env
    assert env.now == plant.horizon == 3600.0 and env.failure is None
    assert not any(isinstance(event, RunFailed) for event in found.events)
    assert found.steps < STEPS
    assert found.invariants is not None and found.invariants.checked == len(found.events)


def concluded(found: Named | Recorded) -> Counter[tuple[str, str]]:
    """The missions concluded, by vehicle and type."""
    return Counter((m.agv.id, mission_type(m.origin)) for m in found.missions.values() if m.concluded_at is not None)


# --- AC-55 ------------------------------------------------------------------------------------------------------------


def named_sr01(*, until: float | None = None) -> Recorded:
    """SR-01 by ``run_sr01`` with its named policies and the built-in demand with ``FixedComposer``, the plant's KPIs
    attached, to 3600 s or, with `until`, to `until` as the observation's end."""
    config = sr01_config()
    if until is not None:
        config = config.replace("run.observation_duration", until)
    return run_sr01(
        kpis=True,
        config=config,
        controller=named_controller(config, area_assignment="AssignAtRelease"),
        demand=builtin_demand(composer=FixedComposer()),
    )


def test_ac55_sr01_order_1_with_named_policies() -> None:
    """AC-55 with named policies (§16.1, §17; P4-D15, P4-D16, P4-D18, W86, W88): SR-01 with ``SR01_POLICIES`` and
    ``builtin_demand(composer=FixedComposer())``, the plant's KPIs attached, run to 3600 with ``PlantInvariants``,
    against the chronology of order 1 derived by hand under W88's reservation, before any run of the named policies.

    - By ``test_chronology.compare``: each of its 165 events once, at the derived instant within 1e-9 s and in the
      derived order within each instant (no ``unordered`` pair; the three ``assumed_order`` groups first); the missions
      with the derived vehicles, pallets, positions and (A, B) ids, rack positions compared by (rack, vertical, level)
      (P4-D15: ``RandomNearestSlot`` draws the side of ``W0:0``, which the derivation fixed to the smaller index); the
      counts (no traffic, stuck, operational or lane wait). Each mission starts on its derived node, B2 to B6 where
      ``B-1``'s interrupted rest move comes to rest.
    - Orders 1 and 2 complete in the run to 3600; order 1's lateness, yard wait, dock stay and C missions' mean time
      from the run's events equal the chronology's (0, 0, 252.3 and 42.05 s).
    - What the derivation states beyond the fixture (its "Orders 2 and 3", read before the run): the C missions' ids
      ``mission-24``, ``-27``, ``-30``, ``-32``, ``-34``, ``-35`` (from 0); order 2's last B mission confirmed at
      1541.598 and concluded at 1596.549 by ``B-1``; order 3's six A missions confirmed at 1805, 1831.9, 1855.1, 1879.2,
      1904.2 and 1930.1; order 3 assigned ``area-0.0`` at 2023.3, where its first B mission is confirmed.
    - A second run of the same set-up to 2400.5 s (``O_W`` is order 1 alone) gives order 1's KPIs of the chronology,
      as plan 3's AC-55 test reads them."""
    found = named_sr01()
    plant, env = found.plant, found.plant.env
    assert env.now == plant.horizon == 3600.0 and env.failure is None
    assert found.steps < STEPS and found.invariants.checked == len(found.events)

    compared = compare(FIXTURE, found, by_vertical=True)
    assert len(compared.chronology["events"]) == 165
    assert [m for m, label in compared.labels.items() if label.startswith("C")] == [
        f"mission-{n}" for n in (24, 27, 30, 32, 34, 35)
    ]
    # each mission starts on its derived node: for B2 to B6 the node on which B-1's interrupted rest move comes to rest
    # (the derivation's assumptions 19 and 20); a vehicle that has not moved yet is on its parking node, P<interface>
    node: dict[str, str] = {}
    starts: dict[str, str] = {}
    for event in found.events:
        if isinstance(event, AgvMoveEnded):
            node[event.agv] = event.node
        elif isinstance(event, MissionStarted) and event.mission in compared.labels:
            starts[compared.labels[event.mission]] = node.get(event.agv, f"P{event.agv[0]}")
    assert starts == {label: derived["start_node"] for label, derived in compared.chronology["missions"].items()}
    expected = expected_kpis(compared.chronology)
    assert expected["dock_stay"] == approx(252.3) and expected["c_mission_time"] == approx(42.05)
    assert (expected["arrival"], expected["lateness"], expected["yard_wait"]) == (1800.0, 0.0, 0.0)
    assert_run_kpis(found, compared, expected)

    # orders 2 and 3, as the derivation states them (sums of tenths and s = sqrt(2.4), 2 s for a B confirmed on a
    # rest move)
    s = 2.4**0.5
    of_type = sorted(found.missions.values(), key=lambda m: (m.confirmed_at, m.id))
    order_2_b = [m for m in of_type if mission_type(m.origin) == "B" and 1200 < m.confirmed_at < 1800]
    assert order_2_b[-1].agv.id == "B-1"
    assert (order_2_b[-1].confirmed_at, order_2_b[-1].concluded_at) == (approx(1538.5 + 2 * s), approx(1595.0 + s))
    order_3_a = [m for m in of_type if mission_type(m.origin) == "A" and 1800 <= m.confirmed_at < 2023]
    assert [m.confirmed_at for m in order_3_a] == [approx(t) for t in (1805, 1831.9, 1855.1, 1879.2, 1904.2, 1930.1)]
    third = plant.orders()[2]
    assert third.area is not None and third.area.id == "area-0.0" and third.assigned_at == approx(2023.3)
    first_b = next(m for m in of_type if mission_type(m.origin) == "B" and m.confirmed_at >= 2023)
    assert (first_b.agv.id, first_b.confirmed_at) == ("B-1", third.assigned_at)

    assert_window_kpis(named_sr01(until=KPI_HORIZON), expected)


# --- SR-02 ------------------------------------------------------------------------------------------------------------


def test_sr02_runs_to_its_horizon_with_named_policies() -> None:
    """SR-02 (§16.2) with the named policies (``ThresholdThenFull`` charging) and the built-in demand with
    ``FixedComposer`` runs to 3600 with ``PlantInvariants`` and no failure. AC-48's facts hold again: at 0 every vehicle
    is idle at the threshold (0.20) and is sent to the station of its interface (the charging slot's only decisions at
    0); its parking place is freed when it leaves the parking node; it arrives after 11 m, at 13.0, with 0.1989 kWh,
    charges 801.1 s to 814.1 and takes no mission before its ``charging.left``, which frees the station's place when it
    leaves the station's node. Review Focus 4 (P4-D8): the A mission of order 1's first pallet (ready at 605) is
    confirmed at the instant of ``A-1``'s ``charging.left``, 814.1, at a question of the missions slot with
    ``PLACE_FREED`` raised. Orders 1 to 3 complete, at SR-01's instants."""
    config = sr02_config()
    ab = Checked()
    levels: dict[str, float] = {}

    def watch(found: Named) -> None:
        vehicles = {agv.id: agv for fleet in found.plant.fleets.values() for agv in fleet.vehicles}

        def started(event: ChargingStarted) -> None:
            level = vehicles[event.agv].battery_level_now()
            assert level is not None
            levels[event.agv] = level

        found.plant.env.bus.subscribe(started, (ChargingStarted,))

    controller = named_controller(config, area_assignment="AssignAtRelease", missions_ab=ab, missions_c=CheckedC())
    found = run_named("SR-02", controller=controller, before=watch, digest=True)
    ran_to_the_horizon(found)
    # the recording slots decide as the registry's: the run is the names-only run of R-05, digest for digest
    assert found.plant.env.fingerprint().digest == DIGESTS["SR-02"]
    plant, events = found.plant, found.events
    vehicles = {agv.id: interface for interface in ("A", "B", "C") for agv in plant.fleets[interface].vehicles}
    assert sorted(vehicles) == ["A-1", "B-1", "C-1"]
    decided = [(e.t, e.slot, e.decision, e.subjects) for e in events if isinstance(e, DecisionApplied) and e.t == 0]
    assert decided == [
        (0, "charging", "charge", (agv, f"station-{interface}")) for agv, interface in sorted(vehicles.items())
    ]
    for agv, interface in vehicles.items():
        own = [e for e in events if getattr(e, "agv", None) == agv]
        (reserved,) = [e for e in own if isinstance(e, ChargingReserved)]
        assert (reserved.t, reserved.station, reserved.from_queue) == (0, f"station-{interface}", False)
        left_parking = next(e for e in own if isinstance(e, ParkingLeft))
        first_move = next(e for e in own if isinstance(e, AgvMoveStarted))
        assert left_parking.area == f"parking-{interface}" and left_parking.t == 0
        assert first_move.from_node == f"P{interface}" and first_move.seq < left_parking.seq
        (charging,) = [e for e in own if isinstance(e, ChargingStarted)]
        travelled = [e for e in own if isinstance(e, AgvMoveStarted) and e.seq < charging.seq]
        assert sum(e.motion["distance"] for e in travelled) == pytest.approx(11.0, abs=1e-12)
        assert travelled[-1].to_node == f"S{interface}"
        assert charging.t == approx(13.0) and charging.station == f"station-{interface}"
        assert levels[agv] == pytest.approx(0.1989, abs=1e-12)
        (ended,) = [e for e in own if isinstance(e, ChargingEnded)]
        assert ended.t == approx(814.1) and ended.t - charging.t == approx(801.1)
        (left_station,) = [e for e in own if isinstance(e, ChargingLeft)]
        leaving = next(e for e in own if isinstance(e, AgvMoveStarted) and e.seq > ended.seq)
        assert leaving.from_node == f"S{interface}" and leaving.seq < left_station.seq
        assert left_station.t == approx(814.1)
        confirmed = [e for e in own if isinstance(e, MissionConfirmed)]
        assert confirmed and all(e.seq > left_station.seq for e in confirmed)
    assert all(not isinstance(e, MissionConfirmed) or e.t > 814.0 for e in events)

    # Review Focus 4: the first A mission at A-1's charging.left, through PLACE_FREED
    (left_a,) = [float(e.t) for e in events if isinstance(e, ChargingLeft) and e.agv == "A-1"]
    first = next(e for e in events if isinstance(e, MissionConfirmed) and e.agv == "A-1")
    assert (first.origin, first.pallet) == ("stand-L1/0", "pallet-0")
    assert float(first.t) == left_a == approx(814.1)
    (asked,) = [a for a in ab.asked if a.t == first.t and a.answer is not None]
    assert "place_freed" in asked.raised
    assert ab.broken == []

    orders = plant.orders()
    assert [order.completed for order in orders] == [True, True, True, False, False]
    assert Counter(e.agv for e in events if isinstance(e, ChargingStarted)) == Counter(dict.fromkeys(vehicles, 1))


# --- AC-53 ------------------------------------------------------------------------------------------------------------


def test_ac53_sr03a_d_with_named_policies() -> None:
    """AC-53 (§16.3; W72, W85, P4-D16, F-34): SR-03A, seed 20261129, with the named policies under ``WaitOnly``, the
    aisle zones of G-38 and its two-lane end aisles, and an order every 300 s (eleven orders, 300 to 3300 s), runs to
    3600 with ``PlantInvariants`` after every event and no failure. Each of ``AB-1`` to ``AB-4`` concludes at least one
    A and one B mission; at most one vehicle is in each row and in each aisle zone at every event (the invariants'
    lane and aisle checks); no ``traffic.wait_started`` names a lane zone among its resources (F-34); no answer of the
    missions slots names a held aisle or a held row."""
    config = sr03a_d_config()
    ab, c = Checked(), CheckedC()
    found = run_named(
        "SR-03A",
        controller=named_controller(config, area_assignment="AssignAtRelease", missions_ab=ab, missions_c=c),
        digest=True,
    )
    ran_to_the_horizon(found)
    # the recording slots decide as the registry's: the run is the names-only run of R-05, digest for digest
    assert found.plant.env.fingerprint().digest == DIGESTS["SR-03A"]
    assert found.invariants is not None and found.invariants.lanes
    plant = found.plant
    assert [order.release for order in plant.orders()] == [300.0 * n for n in range(1, 12)]
    done = concluded(found)
    for agv in ("AB-1", "AB-2", "AB-3", "AB-4"):
        assert done[(agv, "A")] >= 1 and done[(agv, "B")] >= 1, (agv, done)
    waits = [e for e in found.events if isinstance(e, TrafficWaitStarted)]
    assert [e for e in waits if any(r.startswith("lane:") for r in e.resources)] == []
    assert ab.broken == [] and c.broken == []


# --- R-05 -------------------------------------------------------------------------------------------------------------


def bare(name: str) -> tuple[str, str, dict[str, Any]]:
    """The scenario `name` with the semantic digest as its only subscriber (no invariants, no collector, nothing
    recorded), to its horizon: its digest, its demand trace's hash and its streams' states."""
    found = run_named(name, digest=True, invariants=False, record=False)
    env = found.plant.env
    assert env.now == found.plant.horizon == 3600.0 and env.failure is None and found.steps < STEPS
    digest = env.fingerprint().digest
    assert digest is not None
    return digest, found.plant.demand_trace.sha256, streams(env)


def digests(names: list[str]) -> dict[str, str]:
    """The digests of :func:`bare` for `names`: what a fresh process prints."""
    return {name: bare(name)[0] for name in names}


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_r05_a_subscriber_changes_nothing(name: str, tmp_path: Path) -> None:
    """R-05 (design §9): the scenario `name` with the named policies, run twice to 3600 within a cap of steps: with a
    full trace recorder, every collector of the plant (``attach_kpis``) and ``PlantInvariants``; and with the digest as
    its only subscriber. Both have the same digest, demand trace hash and state of every named stream; the trace
    records that digest. For SR-01, SR-02 and SR-03A, whose demand is fixed, the digest is the pinned one; the drawn
    run's is not pinned (W53)."""
    path = tmp_path / f"{name}.simtrace"
    traced = run_named(name, trace=path, kpis=True)
    ran_to_the_horizon(traced)
    env = traced.plant.env
    reference = bare(name)
    assert (env.fingerprint().digest, traced.plant.demand_trace.sha256, streams(env)) == reference
    if name in DIGESTS:
        assert reference[0] == DIGESTS[name]
    trace = Trace.open(path)
    assert trace.fingerprint is not None and trace.fingerprint.digest == reference[0]


_HASH_SEED_SCRIPT = """
import json, sys
from tests.intralogistics.plant.test_named_scenarios import digests
print(json.dumps(digests(sys.argv[1:])))
"""


@pytest.mark.timeout(60)  # measured: at most 2.1 s; two subprocesses of at most 20 s each and the run here
@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_r05_the_digest_is_equal_across_hash_seeds(name: str) -> None:
    """R-05 (design §9, W53): the scenario `name` with the named policies, run in two fresh processes with
    ``PYTHONHASHSEED`` 0 and 1, gives the digest of this process's run; for the three runs of fixed demand it is the
    pinned one. The drawn run's digest holds on this platform only (its demand is drawn; W91) and is not pinned."""
    found = []
    for hash_seed in ("0", "1"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT, name],
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=False,
            timeout=20,  # measured: about 1 s a process; two of them stay under the test's 60 s
        )
        assert completed.returncode == 0, completed.stderr
        found.append(json.loads(completed.stdout.splitlines()[-1])[name])
    assert found == [bare(name)[0]] * 2
    if name in DIGESTS:
        assert found[0] == DIGESTS[name]
