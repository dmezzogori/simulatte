"""The small reference plant (``sr01_config()``), the small plant with batteries (``sr02_config()``) and the
transverse plant (``sr03a_config()``) with the named reference policies.

Every run uses ``plant_controller`` with registry names only (``named_controller(config,
area_assignment="AssignAtRelease")``: the reference set's names, and ``ThresholdThenFull`` for an active battery) and
``builtin_demand(composer=FixedComposer())``, with ``PlantInvariants`` after every event (and so, under
``congestion``, the checks of one vehicle per staging row and per rack aisle). Each run's values were derived by hand
or measured under ``AssignAtRelease``, so these pinned runs name it. The missions slots of the last two plants are the
recording subclasses of ``test_reference_missions`` (``Checked``, ``CheckedC``), which decide as the registry's
classes do and record each question.

- The small reference plant's order 1 against the chronology derived by hand for the named policies
  (``fixtures/sr01_order1_named_chronology.json``), by the comparison of ``test_chronology`` with rack positions
  compared by (rack, vertical, level); order 1's KPIs from a second run to :data:`KPI_HORIZON`.
- The small plant with batteries to its horizon: every vehicle charges before any mission, and the first A mission is
  confirmed at ``A-1``'s ``charging.left``.
- The transverse plant (seed 20261129) under ``WaitOnly`` with an order every 300 s.
- The last two runs, made with the recording slots, have the digests of the names-only runs (:data:`DIGESTS`).
- Observers change nothing: the digests of the three runs are pinned and equal with and without a recorder and every
  collector, and in fresh processes with different ``PYTHONHASHSEED``; a fourth run with drawn demand is equal across
  processes and not pinned, since drawn demand is not guaranteed equal across platforms.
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
    POINT_VEHICLES,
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
from tests.intralogistics.plant.test_generator import automatic_profiles_config
from tests.intralogistics.plant.test_policy_legality import lane_wait
from tests.intralogistics.plant.test_reference_missions import Checked, CheckedC
from tests.intralogistics.plant.test_sr01 import STEPS, Recorded, run_sr01

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).parent / "fixtures" / "sr01_order1_named_chronology.json"


def sr03a_d_config() -> PlantConfig:
    """The transverse plant with an order every 300 s: ``sr03a_config()`` with ``demand.order_interarrival_time``
    constant 300 s, under which the built-in generator issues eleven orders, from 300 to 3300 s (``sr03a_config()``
    itself has the small reference plant's 600 s)."""
    return sr03a_config().replace("demand.order_interarrival_time", Dist.constant(300))


def drawn_config() -> PlantConfig:
    """The plant of ``examples/plant_reference.py`` (``test_generator.automatic_profiles_config``): the small
    reference plant with 12 SKUs, code shares 0.2, 0.3, 0.5, pallet shares 0.5, 0.3, 0.2, four
    profiles, degrees 1 to 2, simplified mode at 45 %, ``Q`` 6, interarrival exponential(600), its profiles constructed
    and calibrated (``prepare_demand``). Its lead time is the small reference plant's constant 1200 s, equal to
    ``k``."""
    return prepare_demand(automatic_profiles_config()).config


SCENARIOS: dict[str, tuple[Callable[[], PlantConfig], Callable[[], DemandFactory]]] = {
    "sr01": (sr01_config, lambda: builtin_demand(composer=FixedComposer())),
    "sr02": (sr02_config, lambda: builtin_demand(composer=FixedComposer())),
    "sr03a": (sr03a_d_config, lambda: builtin_demand(composer=FixedComposer())),
    "drawn": (drawn_config, builtin_demand),
}
"""The four runs whose digests are compared: the small reference plant, the small plant with batteries and the
transverse plant with their fixed demand, and the small reference plant with drawn demand (:func:`drawn_config`), each
with the named policies."""

DIGESTS = {
    "sr01": "09f1adaa0cb259aea99cd2a04cf8d536799875b76766e696716b831337896613",
    "sr02": "ce834e5e8b8bf7d0503acf12e1e91e4af099aa24f4a5c903b96fb9584b30a221",
    "sr03a": "c3ab1037f7754ba7c423d9a5224aa7bc3748d8daf1b7ac423bb143825e85e8e7",
}
"""The digests of the three fixed-demand runs with the named policies, equal on every supported interpreter. They
cover the coordinator's recorded yard and orders. The drawn run's is not pinned: drawn demand is not guaranteed equal
across platforms."""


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
    area_assignment="AssignAtRelease")``) and its demand, to its horizon within :data:`STEPS`; ``PlantInvariants`` after
    every event unless `invariants` is false; with `trace` a full trace recorded there and closed, with `kpis` the
    plant's KPIs attached, with `digest` the semantic digest enabled; with `record` every event and confirmed mission
    kept; `before` is called with the run before it starts."""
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


# --- order 1 of the small reference plant against its chronology derived by hand ------------------------------------


def named_sr01(*, until: float | None = None) -> Recorded:
    """The small reference plant by ``run_sr01`` with its named policies and the built-in demand with ``FixedComposer``,
    the plant's KPIs attached, to 3600 s or, with `until`, to `until` as the observation's end."""
    config = sr01_config()
    if until is not None:
        config = config.replace("run.observation_duration", until)
    return run_sr01(
        kpis=True,
        config=config,
        controller=named_controller(config, area_assignment="AssignAtRelease"),
        demand=builtin_demand(composer=FixedComposer()),
    )


def test_sr01_order_1_follows_its_hand_derived_chronology_with_named_policies() -> None:
    """The small reference plant with ``SR01_POLICIES`` and ``builtin_demand(composer=FixedComposer())``, the plant's
    KPIs attached, run to 3600 with ``PlantInvariants``, against the chronology of order 1 derived by hand, without the
    plant's code, for the named policies. A difference is a defect of the code or of the derivation: it is explained,
    never absorbed by updating the fixture.

    - By ``test_chronology.compare``: each of its 165 events once, at the derived instant within 1e-9 s and in the
      derived order within each instant (no ``unordered`` pair; the three ``assumed_order`` groups first); the missions
      with the derived vehicles, pallets, positions and (A, B) ids, rack positions compared by (rack, vertical, level)
      (``RandomNearestSlot`` draws the side of ``W0:0``, which the derivation fixed to the smaller index); the
      counts (no traffic, stuck, operational or lane wait). Each mission starts on its derived node, B2 to B6 where
      ``B-1``'s interrupted rest move comes to rest.
    - Orders 1 and 2 complete in the run to 3600; order 1's lateness, yard wait, dock stay and C missions' mean time
      from the run's events equal the chronology's (0, 0, 252.3 and 42.05 s).
    - What the derivation states beyond the fixture (its "Orders 2 and 3", read before the run): the C missions' ids
      ``mission-24``, ``-27``, ``-30``, ``-32``, ``-34``, ``-35`` (from 0); order 2's last B mission confirmed at
      1541.598 and concluded at 1596.549 by ``B-1``; order 3's six A missions confirmed at 1805, 1831.9, 1855.1, 1879.2,
      1904.2 and 1930.1; order 3 assigned ``area-0.0`` at 2023.3, where its first B mission is confirmed.
    - A second run of the same set-up to 2400.5 s (order 1 alone has its deadline in the window) gives order 1's KPIs
      of the chronology, as ``test_chronology`` reads them."""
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
    # a vehicle that has not moved yet is on its parking node,
    # P<interface>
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


# --- the small plant with batteries -----------------------------------------------------------------------------------


def test_sr02_runs_to_its_horizon_with_named_policies() -> None:
    """The small plant with batteries with the named policies (``ThresholdThenFull`` charging) and the built-in demand
    with ``FixedComposer`` runs to 3600 with ``PlantInvariants`` and no failure. Every vehicle charges before any
    mission: at 0 every vehicle is idle at the threshold (0.20) and is sent to the station of its interface (the
    charging slot's only decisions at 0); its parking place is freed when it leaves the parking node; it arrives after
    11 m, at 13.0, with 0.1989 kWh, charges 801.1 s to 814.1 and takes no mission before its ``charging.left``, which
    frees the station's place when it leaves the station's node. A charged vehicle is free for a mission when it leaves
    its station: the A mission of order 1's first pallet (ready at 605) is confirmed at the instant of ``A-1``'s
    ``charging.left``, 814.1, at a question of the missions slot with ``PLACE_FREED`` raised. Orders 1 to 3 complete, at
    the instants of the small reference plant."""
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
    found = run_named("sr02", controller=controller, before=watch, digest=True)
    ran_to_the_horizon(found)
    # the recording slots decide as the registry's: the run is the names-only run, digest for digest
    assert found.plant.env.fingerprint().digest == DIGESTS["sr02"]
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

    # the first A mission at A-1's charging.left, through PLACE_FREED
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


# --- the transverse plant with an order every 300 s -------------------------------------------------------------------


def test_sr03a_with_an_order_every_300_s_runs_with_named_policies() -> None:
    """The transverse plant, seed 20261129, with the named policies under ``WaitOnly``, each rack aisle one zone of
    capacity 1 and the end aisles two-lane, and an order every 300 s (eleven orders, 300 to 3300 s), runs to 3600 with
    ``PlantInvariants`` after every event and no failure. Each of ``AB-1`` to ``AB-4`` concludes at least one A and one
    B mission; at most one vehicle is in each row and in each aisle zone at every event (the invariants' lane and aisle
    checks); no vehicle waits for a row (``test_policy_legality.lane_wait``, read when each wait starts: no ``held``
    or ``gated`` wait). One ``traffic.wait_started`` names a lane zone, a ``bundled`` one: AB-1 stands on ``B:3`` at
    2953.876, behind AB-2 going down backbone B, and asks for the leg to ``B:2``, the junction of row 1, with the row's
    zone; ``B:2`` has room, but the 0.8 m segment ``B:2~B:3``, which AB-2's body still covers, has no room for a
    second extent of 2.5 m in the same direction. No answer of the missions slots names a held aisle or a held row."""
    config = sr03a_d_config()
    ab, c = Checked(), CheckedC()
    zone_waits: list[tuple[str, float, str, str, tuple[str, ...]]] = []

    def classify(run: Named) -> None:
        def on(event: TrafficWaitStarted) -> None:
            kind = lane_wait(run.plant, event)
            if kind is not None:
                zone_waits.append((kind, round(float(event.t), 3), event.agv, event.node, tuple(event.blockers)))

        run.plant.env.bus.subscribe(on, (TrafficWaitStarted,))

    found = run_named(
        "sr03a",
        controller=named_controller(config, area_assignment="AssignAtRelease", missions_ab=ab, missions_c=c),
        digest=True,
        before=classify,
    )
    ran_to_the_horizon(found)
    # the recording slots decide as the registry's: the run is the names-only run, digest for digest
    assert found.plant.env.fingerprint().digest == DIGESTS["sr03a"]
    assert found.invariants is not None and found.invariants.lanes
    plant = found.plant
    assert [order.release for order in plant.orders()] == [300.0 * n for n in range(1, 12)]
    done = concluded(found)
    for agv in ("AB-1", "AB-2", "AB-3", "AB-4"):
        assert done[(agv, "A")] >= 1 and done[(agv, "B")] >= 1, (agv, done)
    assert zone_waits == [("bundled", 2953.876, "AB-1", "B:2", ("AB-2",))]
    assert ab.broken == [] and c.broken == []


# --- observers and the hash seed change nothing -----------------------------------------------------------------------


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
def test_a_subscriber_changes_nothing(name: str, tmp_path: Path) -> None:
    """The scenario `name` with the named policies, run twice to 3600 within a cap of steps: with a
    full trace recorder, every collector of the plant (``attach_kpis``) and ``PlantInvariants``; and with the digest as
    its only subscriber. Both have the same digest, demand trace hash and state of every named stream; the trace
    records that digest. For the three runs whose demand is fixed the digest is the pinned one; the drawn run's is not
    pinned."""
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


def test_a_trace_changes_no_decision_and_no_kpi(tmp_path: Path) -> None:
    """The small reference plant with its collectors, with and without a trace: the same decisions and KPIs, and the
    trace holds the KPIs."""
    path = tmp_path / "sr01.simtrace"
    traced, plain = run_named("sr01", trace=path, kpis=True), run_named("sr01", kpis=True, digest=True)
    applied = [
        [(e.t, e.slot, e.decision, e.subjects) for e in found.events if isinstance(e, DecisionApplied)]
        for found in (traced, plain)
    ]
    assert applied[0] == applied[1] and applied[0]
    kpis = plain.plant.env.fingerprint().kpis
    assert traced.plant.env.fingerprint().kpis == kpis and kpis["coordinator/orders_due_completed"] > 0
    fingerprint = Trace.open(path).fingerprint
    assert fingerprint is not None and fingerprint.kpis == kpis


POINT_DIGEST = "a388e35ec485b8a6fa5dbf759cec18532f704fab478b6faa8d38b1ddd9b5be59"
"""The digest of the small reference plant with point vehicles that pass at no cost, with the named policies and its
fixed demand."""


def point_vehicles_digest(config: PlantConfig) -> str:
    """The digest of `config` with ``POINT_VEHICLES`` (length and gap 0, no width, no passing speed), the named
    policies and its fixed demand, run to 3600 with no failure."""
    config = config.with_overrides(POINT_VEHICLES)
    env = plant_environment(config)
    controller = named_controller(config, area_assignment="AssignAtRelease")
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    env.enable_digest()
    steps = checked_run(plant, steps=STEPS)()
    assert env.now == plant.horizon == 3600.0 and env.failure is None and steps < STEPS
    digest = env.fingerprint().digest
    assert digest is not None
    return digest


def test_point_vehicles_give_the_small_plant_with_point_vehicles() -> None:
    """The small reference plant with point vehicles, the named policies and its fixed demand, run to 3600, has the
    digest :data:`POINT_DIGEST`."""
    assert point_vehicles_digest(sr01_config()) == POINT_DIGEST


TRANSVERSE_POINT_DIGEST = "5e8ce30e1ede667a78487a75eff7ac249f3205a1181166ea351b2994f6d91fac"
"""The digest of the transverse plant with an order every 300 s and point vehicles that pass at no cost, with the named
policies. Its vehicles share the two-lane backbones and end aisles, which the small plant's do not."""


def test_point_vehicles_give_the_transverse_plant_with_point_vehicles() -> None:
    """The transverse plant with an order every 300 s (:func:`sr03a_d_config`) and point vehicles, the named policies,
    run to 3600, has the digest :data:`TRANSVERSE_POINT_DIGEST`."""
    assert point_vehicles_digest(sr03a_d_config()) == TRANSVERSE_POINT_DIGEST


_HASH_SEED_SCRIPT = """
import json, sys
from tests.intralogistics.plant.test_named_scenarios import digests
print(json.dumps(digests(sys.argv[1:])))
"""


@pytest.mark.timeout(120)  # two processes of a few seconds, each bounded by 50 s
def test_the_digests_are_equal_across_hash_seeds() -> None:
    """The scenarios with the named policies, run in two fresh processes with ``PYTHONHASHSEED`` 0 and 1, give the same
    digests; those of the three runs of fixed demand are the pinned ones. The drawn run's digest holds on this platform
    only (its demand is drawn) and is not pinned."""
    found = []
    for hash_seed in ("0", "1"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT, *SCENARIOS],
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=False,
            timeout=50,
        )
        assert completed.returncode == 0, completed.stderr
        found.append(json.loads(completed.stdout.splitlines()[-1]))
    assert found[0] == found[1] and found[0].keys() == SCENARIOS.keys()
    assert {name: found[0][name] for name in DIGESTS} == DIGESTS
