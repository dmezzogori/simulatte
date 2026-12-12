"""The random worlds of ``random_worlds.py``: a deterministic description whose draws are those of 0.18.0, runs on
fleets, buffers and transport requests whose fingerprints are pinned, the battery mapping, and a monitor that detects a
violation."""

from __future__ import annotations

import dataclasses
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from simulatte.environment import Environment
from simulatte.events import Deltas, RunFailed
from simulatte.failures import Diagnosis, fail
from simulatte.intralogistics import events as logistics_events
from simulatte.intralogistics import travel
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.network import Segment
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic import Disposition
from simulatte.intralogistics.traffic_holdings import HoldingsLedger
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy
from tests.intralogistics import random_worlds
from tests.intralogistics.traffic_support import TrafficInvariants, TravelWorld, claimed_again_twice
from tests.intralogistics.random_worlds import (
    FEATURES,
    MEASURES,
    UNDERSIZED,
    battery_mapping,
    exercised,
    measures,
    present,
    run_world,
    world_spec,
)

ROOT = Path(__file__).resolve().parents[2]
NOT_IN_A_SPEC = {"a traffic wait", "a stuck wait", "a deadlock", "a make-way move"}
EXERCISED = {
    26: {"a hold-back zone reserved", "the second fleet moves", "a zone held by two"},
    88: {
        "a zone held by two",
        "a recorded length traversed",
        "a block piece traversed",
        "a request cancelled or a mission revoked",
    },
    182: {"the second fleet moves", "a node of capacity 2 held by two", "parking entered"},
    236: {"a block piece traversed", "a one-way arc traversed", "a node of capacity 2 held by two"},
    272: {"a recorded length traversed", "a make-way move"},
}
"""Five worlds and some of what their run under ``ReservationController`` and the default router exercises."""
FAILED = {
    182: ("deadlock", 340.981),
    272: ("deadlock", 180.452),
}
"""How the runs of :data:`EXERCISED` that do not run to their end fail: kind and instant (design §5.7). Under the
battery mapping no battery runs out, and two runs meet a deadlock that no resolution breaks."""
FINGERPRINTS = {
    26: "c65e54da58fda395a19f0ab4c6a77ec7420643eb0cfb856843c389f49ae5e14b",
    88: "16fd64e20b1c33a14e9c6c1bdc3d7670c161829c7f89d4d4b55e2d30bbd790cc",
    182: "48b487f1f8990d16504cab437663ad25bde5b05e47b5f267bd2ad3621df04058",
    236: "96b865df7edefe8e1bd23c08dc4d27a59d841bbe7c1d8d4032412b4d08c0c10d",
    272: "2b4352e624e51060d6566759cc2777870dc89ff68b711fc1079bbdc561667a15",
}
"""``env.fingerprint()`` of the runs of the tests below. They were pinned at the last commit with explicit mode
(e4afae4), where the run built with concrete objects and the run built through the layout gave equal run records, and
re-pinned for each change of the model since (the vehicle's ``wait`` and ``route``, the capacities and the traffic
counters, the energy and failure rules, the eight vehicle states, the fleet layer's state). All are pinned again on
fleets, buffers and transport requests with the battery mapping (plan 1c, Task 13): the worlds are built from the same
draws, so the networks, vehicles and order times are those of 0.18.0, but every run is a run of the new layer. Pinned
again when the vehicle's ``load`` and ``order`` and the fleet's ``pending`` left the state (plan 1c, Task 18): the
events, compared payload by payload, are those of the previous pins. 182 pinned again when ``NearestParking`` left a
vehicle that has just made way where it stands (D1 of the investigation of the deadlock share). All pinned again when
the charging station's ``swap_pool`` and the ``mode`` of ``charging.started`` and ``charging.ended`` left the
projection (W65): the events, initial and final states and ends are those of the previous pins but for those fields.
88 and 182 pinned again when the stock rest slots took the retry rule of W68 (one decision per mission or charge, a
vehicle that must move asked again at a release): 182 now meets its unbroken deadlock at 340.981 instead of 316.938."""
SPEC_DRAWS = "d315166ed39e89e1ff6149ad9f71de3bdcc308a12069edabd27a2c1490cf5e68"
"""SHA-256 of ``repr(world_spec(seed))`` for seeds 0 to 199, each followed by a newline, taken before the worlds moved
to the new layer (plan 1c, Task 13): the draws of `world_spec` are unchanged, so seeds stay comparable."""


SAFETY = {
    (100017, "reservation", "shortest"): (
        {"a passing segment held by two", "a deadlock", "charging"},
        ("battery_depleted", 658.069),
        "e3d04954475d9faae3ecfa186db749c2942f1f436ff7f3a88cc1502df27cb224",
    ),
    (100039, "reservation", "congestion"): (
        {"a zone held by two", "a deadlock"},
        ("deadlock", 501.632),
        "94b606ea3690b41081abf38ca64a5025bf3e016ece94ae1cc9b1604ca99064d8",
    ),
    (100083, "reservation", "fastest"): (
        {"a zone held by two", "a deadlock"},
        None,
        "cb06a199274f3d6bb3ddef855ee8e43b7668b7203838d28f600a0d026636b802",
    ),
    (100040, "reservation", "fastest"): (
        {"a deadlock"},
        ("deadlock", 156.432),
        "5d4a68a4935ae4d4ad75797b97dc6c4bc2b1e96484f4a71c590f983be44799b8",
    ),
    (100045, "free", "fastest"): (
        {"a passing segment traversed", "parking entered", "the second fleet moves"},
        None,
        "facdfc225031c3e3ce2fa7543140ff7a1373560d0508f7a86dc7db8c8ca27ce4",
    ),
}
"""Five runs of the safety check (`benchmarks/layout_safety.py`, spec §8.4), by (seed, controller, router): what each
exercises, how it ends (None when it reaches its end, else the kind and instant of its ``RunFailure``, design §5.7) and
its ``env.fingerprint()``. Pinned again on fleets, buffers and transport requests with the battery mapping (plan 1c,
Task 13), and when the vehicle's ``load`` and ``order`` and the fleet's ``pending`` left the state (Task 18, the same
events), after a history of re-pins on 0.18.0's layer (the vehicle's ``wait`` and ``route``, the capacities and the
traffic counters, the energy and failure rules, the give-up bound of the traffic policy, the eight vehicle states, the
fleet layer's state). 100017 is an undersized world (`UNDERSIZED`) and still runs out of battery; 100083 and 100045,
which did before, now reach their end; 100039 now meets a deadlock no resolution breaks. Together they exercise
charging, a zone and a passing segment held by two, a deadlock, and both failure kinds, which the monitor checks up to
the failure. The fingerprints are pinned again when the charging station's ``swap_pool`` and the ``mode`` of the
charging events left the projection (W65; the same events, states and ends but for those fields)."""


def test_world_spec_is_deterministic_per_seed():
    assert world_spec(45) == world_spec(45)
    assert world_spec(45) != world_spec(46)
    code = "from tests.intralogistics.random_worlds import world_spec; print(repr(world_spec(45)))"
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": hash_seed}
        out = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True
        )
        assert out.stdout.strip() == repr(world_spec(45))


def test_world_spec_draws_are_those_taken_before_the_new_layer():
    """Every draw of `world_spec` for seeds 0 to 199 is the one taken before the worlds moved to fleets, buffers and
    requests (:data:`SPEC_DRAWS`): the battery mapping and the buffers are made where a world is built. Three fields
    that no world applies were renamed when 0.18.0's names went (plan 1c, Task 18); the repr is read with the names
    they had when the digest was taken."""
    suffixes = (("low_battery", "_threshold"), ("critical_battery", "_threshold"), ("clear_service", "_nodes"))
    renamed = [(f"{name}=", f"{name}{suffix}=") for name, suffix in suffixes]
    digest = hashlib.sha256()
    for seed in range(200):
        text = repr(world_spec(seed))
        for name, then in renamed:
            text = text.replace(name, then)
        digest.update(text.encode())
        digest.update(b"\n")
    assert digest.hexdigest() == SPEC_DRAWS


def test_the_battery_mapping_keeps_the_draws_and_only_ever_raises_a_low_capacity():
    """A world without a low battery and an undersized world keep their capacity; every other low battery is mapped to
    at least its drawn capacity, the threshold being ``THRESHOLD``; second fleets keep 1e9."""
    mapped = 0
    for seed in [*range(100000, 100200), *sorted(UNDERSIZED)]:
        spec = world_spec(seed)
        drawn = spec.fleets[0].vehicle.battery_capacity
        capacity, threshold = battery_mapping(spec)
        assert threshold == random_worlds.THRESHOLD
        if drawn >= 1e9 or seed in UNDERSIZED:
            assert capacity == drawn, seed
        else:
            assert capacity >= drawn, seed
            mapped += capacity > drawn
        assert all(fleet.vehicle.battery_capacity == 1e9 for fleet in spec.fleets[1:])
    assert mapped > 50


def test_an_undersized_world_runs_out_of_battery_and_the_same_world_mapped_does_not(monkeypatch):
    """100041 keeps its drawn battery and fails ``battery_depleted`` under both controllers; with the mapping (the seed
    taken out of the undersized list) the same world has no failure of that kind."""
    for controller in ("reservation", "free"):
        record = run_world(world_spec(100041), controller=controller, router="shortest")
        assert record.failure is not None and record.failure[0] == "battery_depleted" and not record.violations
    monkeypatch.setattr(random_worlds, "UNDERSIZED", frozenset())
    for controller in ("reservation", "free"):
        record = run_world(world_spec(100041), controller=controller, router="shortest")
        assert record.failure is None or record.failure[0] != "battery_depleted"
        assert not record.violations


@pytest.mark.parametrize("router", ["shortest", "fastest", "congestion"])
def test_a_battery_emptied_while_queued_fails_the_run_whatever_the_router(monkeypatch, router):
    """World 100039 under ``FreeFlowController`` with its drawn battery (the seed put among the undersized worlds):
    agv-d waits for a place at the station in ``CHARGING_WAIT`` while its idle power empties its battery. Under every
    router the run fails ``battery_depleted`` at 567.619, the instant its charge travel starts; before the fix of part
    4, a router that costs by time found no route for a vehicle that cannot move and the run raised ``ValueError``."""
    monkeypatch.setattr(random_worlds, "UNDERSIZED", frozenset({100039}))
    record = run_world(world_spec(100039), controller="free", router=router)
    assert record.failure is not None and (record.failure[0], round(record.failure[1], 3)) == (
        "battery_depleted",
        567.619,
    )
    assert not record.violations


def test_the_battery_mapping_refuses_a_share_that_is_not_positive(monkeypatch):
    monkeypatch.setattr(random_worlds, "THRESHOLD", 0.1)
    with pytest.raises(ValueError, match="no capacity"):
        battery_mapping(world_spec(100005))


def test_a_world_whose_fleet_cannot_reach_a_charger_everywhere_gets_a_capacity_for_the_whole_run():
    """2000877: its only charger lies where 15 of the 20 nodes, among them agv-f's start and every buffer of the fleet,
    have no route; the threshold rule gave 472.84 (drawn 85.85), which ran out in all six runs. The whole-run rule
    gives the horizon times the largest power, ``H * (v + p) / (1 - FLOOR)``. 100005, whose fleet reaches its charger
    from everywhere, keeps the threshold rule."""
    spec = world_spec(2000877)
    assert random_worlds.charge_unreachable(spec)
    assert battery_mapping(spec)[0] == pytest.approx(296224.98142, rel=1e-9)
    assert not random_worlds.charge_unreachable(world_spec(100005))


@pytest.mark.parametrize("controller", ["reservation", "free"])
@pytest.mark.parametrize("router", ["shortest", "fastest", "congestion"])
def test_the_world_that_could_not_charge_reaches_its_end_with_the_whole_run_capacity(controller, router):
    """2000877 failed ``battery_depleted`` in all six runs under the threshold rule (Task 20); mapped for the whole
    run, every run reaches its end with no violation."""
    record = run_world(world_spec(2000877), controller=controller, router=router)
    assert record.failure is None and record.quiescent and not record.violations


def test_a_mapped_world_charges_queues_at_a_full_station_and_reaches_its_end():
    """100005 under ``ReservationController`` and the shortest-distance router: its mapped batteries are charged three
    times, a vehicle enters ``CHARGING_WAIT`` twice to wait for a place at a full station (W62), and the run reaches its
    end with no violation."""
    spec = world_spec(100005)
    assert spec.fleets[0].vehicle.battery_capacity < battery_mapping(spec)[0]
    record = run_world(spec, controller="reservation", router="shortest")
    assert record.failure is None and record.quiescent and not record.violations
    kinds = [kind for kind, _ in record.events]
    queued = [
        f
        for kind, f in record.events
        if kind is logistics_events.AgvStateChanged and dict(f)["state"] == "CHARGING_WAIT"
    ]
    assert (kinds.count(logistics_events.ChargingStarted), len(queued)) == (3, 2)


def test_the_monitor_reports_a_pallet_reservation_owned_by_a_mission_that_is_over(monkeypatch):
    """The pallet invariants after every event: with every mission read as over, a reservation has no live owner."""
    from simulatte.intralogistics.mission import Mission

    monkeypatch.setattr(Mission, "live", property(lambda self: False))
    assert "pallet invariants" in _kinds(run_world(world_spec(88), controller="reservation"))


def test_the_monitor_reports_state_durations_that_do_not_sum_to_the_time(monkeypatch):
    """A vehicle whose accounted duration of a state loses 0.5 when it leaves the state."""
    from simulatte.intralogistics.agv import AGV

    transition = AGV.transition_to

    def losing(self, new_state):
        old = self.state
        transition(self, new_state)
        self.state_durations[old] -= 0.5

    monkeypatch.setattr(AGV, "transition_to", losing)
    assert "state durations differ from the time observed" in _kinds(
        run_world(world_spec(88), controller="reservation")
    )


def test_the_measures_of_a_run_count_its_events():
    record = run_world(world_spec(88), controller="reservation")
    found = measures(record)
    assert list(found) == list(MEASURES)
    kinds = [kind for kind, _ in record.events]
    assert found["arcs"] == kinds.count(logistics_events.AgvMoveEnded) > 0
    assert found["traffic waits"] == kinds.count(logistics_events.TrafficWaitStarted) > 0
    assert found["missions concluded"] == kinds.count(logistics_events.MissionConcluded) > 0
    assert found["reached the end"] == 1.0 and found["simulated time"] == record.now


def test_no_world_has_two_nodes_at_one_position():
    for seed in range(200):
        positions = [(x, y) for _, x, y in world_spec(seed).nodes]
        assert len(set(positions)) == len(positions), seed


def test_every_world_has_vehicles_in_every_fleet():
    for seed in range(1000):
        fleets = world_spec(seed).fleets
        assert len(fleets[0].agvs) >= 2 and all(fleet.agvs for fleet in fleets), seed


@pytest.mark.parametrize("seed", sorted(EXERCISED))
def test_a_world_reproduces_its_pinned_run(seed):
    spec = world_spec(seed)
    layout = run_world(spec, controller="reservation")
    assert layout.events and not layout.violations
    failure = None if layout.failure is None else (layout.failure[0], round(layout.failure[1], 3))
    assert failure == FAILED.get(seed) and layout.quiescent is (failure is None)
    assert layout.fingerprint.digest == FINGERPRINTS[seed]
    assert EXERCISED[seed] <= exercised(spec, layout.events) <= present(spec) | NOT_IN_A_SPEC


def test_the_monitor_reports_an_admission_that_ignores_node_capacity(monkeypatch):
    admit = HoldingsLedger.blockers

    def blockers(self, agv, item, among=None):
        if among is None and isinstance(item.resource, Node):
            return []
        return admit(self, agv, item, among)

    monkeypatch.setattr(HoldingsLedger, "blockers", blockers)
    record = run_world(world_spec(88), controller="reservation")
    found = {violation[1] for violation in record.violations}
    assert {"PHYSICAL node over capacity", "LEDGER node over capacity"} <= found


def test_the_monitor_reports_a_built_network_that_differs_from_the_spec(monkeypatch):
    """The monitor's geometry comes from the spec, so a layout that loses a recorded length is noticed."""
    from simulatte.layout import types

    declare = types.Explicit.__init__

    def without_lengths(self, graph, **options):
        declare(self, graph, **options)
        object.__setattr__(self, "arcs", tuple(dataclasses.replace(arc, length=None) for arc in self.arcs))

    monkeypatch.setattr(types.Explicit, "__init__", without_lengths)
    record = run_world(world_spec(88), controller="reservation")
    assert "built arcs differ from the spec" in {violation[1] for violation in record.violations}


def test_the_monitor_reports_a_move_on_an_arc_the_spec_lacks_and_goes_on(monkeypatch):
    """The reference graph loses the first arc a vehicle uses: the geometry violation is kept, then the move is
    reported, and the run is not cut short by an exception."""
    spec = world_spec(88)
    probe = run_world(spec, controller="reservation")
    moves = [dict(fields) for kind, fields in probe.events if kind is logistics_events.AgvMoveStarted]
    used = {moves[0]["from_node"], moves[0]["to_node"]}
    reference = random_worlds.reference_graph

    def without_the_used_arc(spec):
        graph = reference(spec)
        arcs = [
            Arc(a, b, False, speed_limit=arc.speed_limit, length=arc.length, passing=arc.passing)
            for a in graph.nodes
            for b in graph.neighbors(a)
            if {a.id, b.id} != used
            for arc in (graph.arc_between(a, b),)
        ]
        return LayoutGraph(list(graph.nodes), arcs)

    monkeypatch.setattr(random_worlds, "reference_graph", without_the_used_arc)
    record = run_world(spec, controller="reservation")
    found = {violation[1] for violation in record.violations}
    assert {"built arcs differ from the spec", "move on an arc the spec does not have"} <= found
    assert record.quiescent and len(record.events) == len(probe.events)


def _declared_with(monkeypatch, change):
    """Make every ``Explicit`` carry what `change` turns its capacities and zones into (a scratch layout bug)."""
    from simulatte.layout import types

    declare = types.Explicit.__init__

    def wrong(self, graph, **options):
        declare(self, graph, **options)
        change(self)

    monkeypatch.setattr(types.Explicit, "__init__", wrong)


def test_the_monitor_reports_a_node_capacity_the_layout_resolves_wrongly(monkeypatch):
    spec = world_spec(182)
    assert spec.capacities
    node_id = spec.capacities[0][0]

    def lose_one(explicit):
        nodes = tuple(
            dataclasses.replace(node, capacity=None) if node.id == node_id else node for node in explicit.nodes
        )
        object.__setattr__(explicit, "nodes", nodes)

    _declared_with(monkeypatch, lose_one)
    record = run_world(spec, controller="reservation")
    assert "built node capacities differ from the spec" in {violation[1] for violation in record.violations}


@pytest.mark.parametrize("what", ["capacity", "hold_back", "members", "missing"])
def test_the_monitor_reports_a_zone_the_layout_resolves_wrongly(monkeypatch, what):
    spec = world_spec(26)
    assert spec.zones and any(zone.hold_back for zone in spec.zones)

    def alter(explicit):
        zones = {zone_id: dict(zone) for zone_id, zone in explicit.zones.items()}
        first = sorted(zones, key=lambda zone_id: -len(zones[zone_id]["members"]))[0]  # the zone with most members
        assert len(zones[first]["members"]) > 1
        if what == "capacity":
            zones[first]["capacity"] = zones[first].get("capacity", 1) + 1
        elif what == "hold_back":
            zones[first]["hold_back"] = not zones[first].get("hold_back", False)
        elif what == "members":
            zones[first]["members"] = list(zones[first]["members"])[:-1]
        else:
            del zones[first]
        object.__setattr__(explicit, "zones", zones)

    _declared_with(monkeypatch, alter)
    record = run_world(spec, controller="reservation")
    assert "built zones differ from the spec" in {violation[1] for violation in record.violations}


def test_the_features_are_named_once():
    assert len(set(FEATURES)) == len(FEATURES) and NOT_IN_A_SPEC <= set(FEATURES)


def test_a_parking_slot_held_by_an_agv_resting_elsewhere_is_a_violation(monkeypatch):
    monkeypatch.setattr(ParkingArea, "leave", lambda self, agv: None)  # slots are never given back
    record = run_world(world_spec(619), controller="free", router="shortest")
    assert "parking slot of an AGV resting elsewhere" in {violation[1] for violation in record.violations}


def _forget_to_scan_after_a_release(self, agv, gone):
    """`ReservationController._drop` without the scan that grants the waits the release unblocks."""
    if not gone:
        return
    self._changes += 1
    self._revision += 1
    self.ledger.drop(agv, gone)


def _suppress_stuck_reports(monkeypatch):
    monkeypatch.setattr(ReservationController, "_report_one", lambda self, waiting, blockers: False)


def _no_scan_after_a_release(monkeypatch):
    monkeypatch.setattr(ReservationController, "_drop", _forget_to_scan_after_a_release)


NO_SCAN_SEED = 9936206
"""A world whose run under the shortest-distance router reaches its end with an open wait that a release unblocked, when
releases do not scan. 9931677, used on 0.18.0's layer, no longer shows it on fleets, buffers and requests; this seed is
the first of 9936200 to 9936499 that does (plan 1c, Task 13)."""


@pytest.mark.parametrize(
    ("patch", "seed", "router"),
    [
        (_suppress_stuck_reports, 26, "shortest"),
        # A grant never came: releases do not scan.
        (_no_scan_after_a_release, NO_SCAN_SEED, "shortest"),
    ],
)
def test_an_open_wait_with_no_report_is_a_violation(monkeypatch, patch, seed, router):
    """The check at the end of a run that ran to it."""
    patch(monkeypatch)
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert record.failure is None
    assert "open wait with no report" in {violation[1] for violation in record.violations}


def _kinds(record):
    return {violation[1] for violation in record.violations}


def _report_unresolved_instead_of_stuck(monkeypatch):
    """A stuck wait is reported as an unresolved deadlock of its AGV alone, though nothing is deadlocked."""
    report = ReservationController._report_one

    def report_one(self, waiting, blockers):
        if waiting.stuck or self._stuck(waiting, blockers) is None:
            return report(self, waiting, blockers)
        waiting.stuck = True
        self._env.emit(logistics_events.TrafficDeadlock(agvs=(waiting.agv.id,), victim=None, action="unresolved"))
        return False

    monkeypatch.setattr(ReservationController, "_report_one", report_one)


def _detect_without_the_reduction(monkeypatch):
    """Deadlock detection takes every stopped wait for deadlocked: it reports deadlocks it should not."""
    reduce = ReservationController._reduce
    monkeypatch.setattr(
        ReservationController,
        "_reduce",
        lambda self, waiters, *, gates: list(waiters) if not gates else reduce(self, waiters, gates=gates),
    )


def _stuck_reported_with_no_blocker(monkeypatch):
    stuck = ReservationController._stuck

    def empty(self, waiting, blockers):
        return None if stuck(self, waiting, blockers) is None else {}

    monkeypatch.setattr(ReservationController, "_stuck", empty)


def _stuck_reported_with_dispositions_swapped(monkeypatch):
    """Each blocker of a stuck report is given another disposition: an idle one stalled, the others idle."""
    stuck = ReservationController._stuck
    swapped = {"IDLE": "STALLED", "WAITING": "IDLE", "STALLED": "IDLE"}

    def swap(self, waiting, blockers):
        found = stuck(self, waiting, blockers)
        return None if found is None else {agv: swapped[state] for agv, state in found.items()}

    monkeypatch.setattr(ReservationController, "_stuck", swap)


def _stuck_reported_twice(monkeypatch):
    report = ReservationController._report_one

    def twice(self, waiting, blockers):
        reported = report(self, waiting, blockers)
        if reported:
            waiting.stuck = False
            report(self, waiting, blockers)
        return reported

    monkeypatch.setattr(ReservationController, "_report_one", twice)


def _stuck_on_direct_blockers_only(monkeypatch):
    """The stuck rule of spec §7.9 applied to the wait's own blockers only: a waiting blocker counts whatever its own
    wait is blocked by, so a wait is reported while a blocker of a blocker moves or serves."""

    def stuck(self, waiting, blockers):
        found = {}
        for blocker in blockers:
            motion = blocker.agv.motion
            if motion is not None and motion.get("stalled"):
                found[blocker.agv.id] = "STALLED"
            elif blocker.disposition in (Disposition.IDLE, Disposition.WAITING):
                found[blocker.agv.id] = blocker.disposition.name
            else:
                return None
        return found

    monkeypatch.setattr(ReservationController, "_stuck", stuck)


def _stuck_with_a_moving_blocker_left_out(monkeypatch):
    """A blocker that moves or serves is left out of the stuck rule and of the report, instead of making the wait not
    stuck."""

    def stuck(self, waiting, blockers):
        found = {}
        reached = {waiting}
        todo = [(waiting, blockers)]
        while todo:
            current, current_blockers = todo.pop()
            for blocker in current_blockers:
                if blocker.disposition not in (Disposition.IDLE, Disposition.WAITING):
                    continue
                if current is waiting:
                    found[blocker.agv.id] = blocker.disposition.name
                if blocker.disposition is Disposition.WAITING and self._pending[blocker.agv] not in reached:
                    behind = self._pending[blocker.agv]
                    reached.add(behind)
                    todo.append((behind, self._blocking(behind)))
        return found

    monkeypatch.setattr(ReservationController, "_stuck", stuck)


def _deadlock_reports_changed(monkeypatch, change):
    """Every `traffic.deadlock` is replaced by `change(event)`, or dropped when it returns None."""
    emit = Environment.emit

    def changed(self, event):
        if isinstance(event, logistics_events.TrafficDeadlock):
            event = change(event)
            if event is None:
                return None
        return emit(self, event)

    monkeypatch.setattr(Environment, "emit", changed)


def _resolved_deadlocks_not_reported(monkeypatch):
    _deadlock_reports_changed(monkeypatch, lambda event: None if event.victim is not None else event)


def _resolved_deadlocks_reported_one_member_short(monkeypatch):
    """A resolved report of three AGVs or more leaves out its last member that is not the victim: what is listed is
    still deadlocked, but not the whole deadlocked set."""

    def short(event):
        if event.victim is None or len(event.agvs) < 3:
            return event
        drop = [agv for agv in event.agvs if agv != event.victim][-1]
        agvs = tuple(agv for agv in event.agvs if agv != drop)
        return logistics_events.TrafficDeadlock(agvs=agvs, victim=event.victim, action=event.action)

    _deadlock_reports_changed(monkeypatch, short)


def _deadlocks_resolved_in_name_only(monkeypatch):
    """A deadlock is reported once as resolved by its first member giving up, though nothing is staged: every member
    keeps waiting, and detection ends there."""

    class Unresolved(Exception):
        pass

    detect = ReservationController._detect

    def resolve(self, deadlocked):
        ids = tuple(sorted(waiting.agv.id for waiting in deadlocked))
        faked = self.__dict__.setdefault("_faked", set())
        if ids not in faked:
            faked.add(ids)
            self._env.emit(logistics_events.TrafficDeadlock(agvs=ids, victim=ids[0], action="give_up"))
        raise Unresolved

    def detect_in_name_only(self):
        try:
            detect(self)
        except Unresolved:
            pass

    monkeypatch.setattr(ReservationController, "_resolve", resolve)
    monkeypatch.setattr(ReservationController, "_detect", detect_in_name_only)


def _stuck_reported_with_an_unknown_blocker(monkeypatch):
    stuck = ReservationController._stuck

    def ghost(self, waiting, blockers):
        found = stuck(self, waiting, blockers)
        return None if found is None else {**found, "ghost-1": "IDLE"}

    monkeypatch.setattr(ReservationController, "_stuck", ghost)


def _slot_given_back_at_the_decision(monkeypatch):
    """The place of a trip to park is given back as soon as it is reserved: the AGV travels to the node without it (its
    move finds no reservation there, so its arrival takes no place)."""
    reserve = ParkingArea.reserve

    def reserve_and_give_back(self, agv):
        reserve(self, agv)
        self.release(agv, "stopped")

    monkeypatch.setattr(ParkingArea, "reserve", reserve_and_give_back)


def _every_slot_given_back_twice(monkeypatch):
    """Every give-back emits `parking.left` twice, the second for a slot that is no longer held."""
    leave = ParkingArea.leave

    def twice(self, agv):
        leave(self, agv)
        self.env.emit(logistics_events.ParkingLeft(area=self.id, agv=agv.id, deltas=Deltas.build().done()))

    monkeypatch.setattr(ParkingArea, "leave", twice)


def _slot_given_back_as_a_wait_opens(monkeypatch):
    """The place of a trip to park is given back (``stopped``) as its AGV, still on the way to the area's node, enters a
    real traffic wait (the wait is open), as if the wait ended the travel; the AGV goes on to the node. Unlike a return
    to the retry delay of a give-up, which ends the travel (W61, Task 20), the monitor must report it. A later
    give-back, arrival or departure of a place no longer held is skipped."""
    areas: list[ParkingArea] = []
    reserve, release, arrive, leave = ParkingArea.reserve, ParkingArea.release, ParkingArea.arrive, ParkingArea.leave
    enter = AGV._enter_traffic_wait

    def reserve_and_note(self, agv):
        if self not in areas:
            areas.append(self)
        reserve(self, agv)

    def enter_and_give_back(self):
        for area in areas:
            if self in area.reserved and self.current_node != area.node:
                release(area, self, "stopped")
        enter(self)

    monkeypatch.setattr(ParkingArea, "reserve", reserve_and_note)
    monkeypatch.setattr(AGV, "_enter_traffic_wait", enter_and_give_back)
    monkeypatch.setattr(
        ParkingArea, "release", lambda self, agv, reason: release(self, agv, reason) if agv in self.reserved else None
    )
    monkeypatch.setattr(ParkingArea, "arrive", lambda self, agv: arrive(self, agv) if agv in self.reserved else None)
    monkeypatch.setattr(ParkingArea, "leave", lambda self, agv: leave(self, agv) if agv in self.parked else None)


@pytest.mark.parametrize(
    ("patch", "seed", "router", "kind"),
    [
        (_report_unresolved_instead_of_stuck, 26, "shortest", "deadlock report differs from the deadlocked set"),
        (_detect_without_the_reduction, 26, "shortest", "deadlock report differs from the deadlocked set"),
        (_stuck_reported_with_no_blocker, 26, "shortest", "stuck report with no blocker"),
        (_stuck_reported_with_dispositions_swapped, 26, "shortest", "stuck report gives a blocker another disposition"),
        (_stuck_reported_twice, 26, "shortest", "stuck report repeated for one wait"),
        (_stuck_on_direct_blockers_only, 26, "shortest", "stuck report of a wait that reaches a blocker not at rest"),
        (
            _stuck_with_a_moving_blocker_left_out,
            26,
            "shortest",
            "stuck report leaves out a holder that blocks the wait",
        ),
        (_resolved_deadlocks_not_reported, 26, "shortest", "deadlock not reported"),
        (
            _resolved_deadlocks_reported_one_member_short,
            26,
            "shortest",
            "deadlock report differs from the deadlocked set",
        ),
        (_deadlocks_resolved_in_name_only, 26, "shortest", "deadlock report names a victim whose wait did not end"),
        (_deadlocks_resolved_in_name_only, 26, "shortest", "deadlock left at the end of the instant"),
        (_stuck_reported_with_an_unknown_blocker, 26, "shortest", "stuck report names an AGV the world does not have"),
        (
            _slot_given_back_at_the_decision,
            26,
            "shortest",
            "parking slot given back during a travel to the area's node",
        ),
        (_every_slot_given_back_twice, 26, "shortest", "parking slot given back that was not held"),
        (
            _slot_given_back_as_a_wait_opens,
            182,
            "shortest",
            "parking slot given back during a travel to the area's node",
        ),
        (
            _slot_given_back_as_a_wait_opens,
            619,
            "shortest",
            "parking slot given back during a travel to the area's node",
        ),
    ],
)
def test_a_wrong_or_missing_traffic_report_is_a_violation(monkeypatch, patch, seed, router, kind):
    """What a `traffic.wait_stuck` or a `traffic.deadlock` says is checked at its event, and every deadlock is
    reported, by the monitor's own reading of the events and of the replayed holdings."""
    patch(monkeypatch)
    assert kind in _kinds(run_world(world_spec(seed), controller="reservation", router=router))


def _slot_given_back_after_arrival(monkeypatch, delay):
    """A trip to park that arrives gives its place back `delay` later, while the AGV rests on the area's node (0: as
    it arrives), instead of when it next departs; the departure then finds nothing to give back."""
    arrive, leave = ParkingArea.arrive, ParkingArea.leave

    def arrive_and_leave_later(self, agv):
        arrive(self, agv)
        if not self.env.activated:
            return

        def later():
            yield self.env.timeout(delay)
            if agv in self.parked and agv.current_node == self.node and agv.state.name == "IDLE":
                leave(self, agv)

        self.env.process(later())

    def leave_if_parked(self, agv):
        if agv in self.parked:
            leave(self, agv)

    monkeypatch.setattr(ParkingArea, "arrive", arrive_and_leave_later)
    monkeypatch.setattr(ParkingArea, "leave", leave_if_parked)


@pytest.mark.parametrize(("delay", "at"), [(0.0, 53.001), (5.0, 58.001)])
def test_a_slot_given_back_while_its_agv_rests_parked_is_a_violation(monkeypatch, delay, at):
    """Seed 619 (`FreeFlowController`): agv-a arrives on P1's node at 53.0 and rests there, parked; a slot given back
    then, or 5 later, is reported at that instant (spec §7.10: it goes back when the AGV next departs)."""
    _slot_given_back_after_arrival(monkeypatch, delay)
    record = run_world(world_spec(619), controller="free", router="shortest")
    (found, *_) = [
        v for v in record.violations if v[1] == "parking slot given back while the AGV rests on the area's node"
    ]
    assert found[0] == pytest.approx(at, abs=1e-3) and found[2:] == ("P1", "agv-a")


def _no_slot_ever_taken(monkeypatch):
    """A trip to park takes no place: the area is asked for room and nothing is reserved, so the AGV travels to the
    area's node and rests there without a place, and no parking event is emitted."""
    monkeypatch.setattr(ParkingArea, "reserve", lambda self, agv: None)


@pytest.mark.parametrize(
    ("seed", "controller", "at", "node", "agv"),
    [(619, "free", 47.521, "g0_0", "agv-a"), (26, "reservation", 158.079, "g0_0", "agv-e")],
)
def test_a_trip_to_park_without_a_slot_is_a_violation_as_it_starts(monkeypatch, seed, controller, at, node, agv):
    """Trips to park that take no slot: the first is reported at the instant the AGV is sent to the parking node (spec
    §7.10: the slot is taken at the decision). With the slots taken, neither run has a violation (above)."""
    _no_slot_ever_taken(monkeypatch)
    record = run_world(world_spec(seed), controller=controller, router="shortest")
    (found, *_) = [v for v in record.violations if v[1] == "trip to park without a slot"]
    assert found[0] == pytest.approx(at, abs=1e-3) and found[2:] == (node, agv)


def _instants(record, kind, agv, **fields):
    """The instants, to the millisecond, of the events of `kind` about `agv` whose fields have the given values."""
    found = []
    for event, payload in record.events:
        values = dict(payload)
        if event is kind and values["agv"] == agv and all(values[key] == value for key, value in fields.items()):
            found.append(round(values["t"], 3))
    return found


def _back_into_the_delay(record, agv):
    """The instants, to the millisecond, at which a move of `agv` to park gave its slot back (``parking.released`` with
    reason ``stopped``) and the next state change of `agv`, at that instant and with no mission event of `agv` between,
    is ``TRAFFIC_WAIT`` from ``UNLOADED_TRAVEL``: the move gave up back into a retry delay still running, not into
    ``IDLE`` followed by a new give-up of the mission."""
    found, released = [], None
    for event, payload in record.events:
        values = dict(payload)
        if values.get("agv") != agv:
            continue
        if event is logistics_events.ParkingReleased:
            released = values["t"] if values["reason"] == "stopped" else None
        elif released is not None and event.type_name.startswith("mission."):
            released = None
        elif released is not None and event is logistics_events.AgvStateChanged:
            if (values["t"], values["state"], values["previous"]) == (released, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"):
                found.append(round(released, 3))
            released = None
    return found


def test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel():
    """W61: a vehicle in the retry delay of a mission's give-up is sent to park out of the way; the move gives up in a
    deadlock, its slot is given back (``stopped``) and the vehicle goes back to ``TRAFFIC_WAIT``, its retry delay, not
    to ``IDLE``. The travel has ended there: before the fix of Task 20 the monitor reported "parking slot given back
    during a travel to the area's node" at these instants. In 2000422 fastest the third such give-up, at 76.713, is gone
    with W63: ``agv-d``'s make-way moves have given up three times since 29.969 (64.215, 72.963, 74.838) with no move
    arriving and no mission concluded, so its move of 75.838 is offered no give-up and ``agv-c`` reroutes instead. The
    case of 2000040 shortest (``agv-f`` at 396.493 and 398.195) is gone since ``NearestParking`` leaves a vehicle that
    has just made way where it stands (D1); no other world found shows it (2000000 to 2000299 shortest, 100000 to
    100299 under each router)."""
    record = run_world(world_spec(2000422), controller="reservation", router="fastest")
    assert _back_into_the_delay(record, "agv-d") == [72.963, 74.838]
    assert not record.violations


def test_a_trip_to_park_pre_empted_in_its_instant_needs_no_slot():
    """2000575 fastest: agv-a, queued at the full station C0, is sent to park on g3_1 out of the way (slot reserved at
    991.355); in the same instant a place frees and the charging slot takes it from the queue, which pre-empts the move
    (W47, ``parking.released`` with reason ``preempted``); the vehicle stops at c04 and is routed to charge. The trip
    no longer goes to the area: before the fix of Task 20 the monitor reported "trip to park without a slot"."""
    record = run_world(world_spec(2000575), controller="reservation", router="fastest")
    assert 991.355 in _instants(record, logistics_events.AgvRouted, "agv-a", reason="make_way", destination="g3_1")
    assert 991.355 in _instants(record, logistics_events.ParkingReleased, "agv-a", reason="preempted")
    assert 998.792 in _instants(record, logistics_events.AgvRouted, "agv-a", reason="charging")
    assert record.failure is None and not record.violations


def test_a_trip_to_park_routed_again_after_its_pre_emption_without_a_slot_is_a_violation(monkeypatch):
    """The exemption of a pre-empted trip lasts until the AGV is routed again: in 2000575 fastest, the pre-emption of
    agv-a's move to park on g3_1 at 991.355 is followed, in the same instant, by a route of reason ``rest`` back to
    g3_1 that takes no slot (an ``agv.routed`` the mutant emits after the give-back). That trip is reported."""
    release = ParkingArea.release

    def release_and_route_back(self, agv, reason):
        release(self, agv, reason)
        if reason == "preempted":
            node = agv.current_node.id
            self.env.emit(
                logistics_events.AgvRouted(
                    agv=agv.id,
                    origin=node,
                    destination=self.node.id,
                    nodes=(node, self.node.id),
                    cost=0.0,
                    reason="rest",
                    deltas=Deltas.build().done(),
                )
            )

    monkeypatch.setattr(ParkingArea, "release", release_and_route_back)
    record = run_world(world_spec(2000575), controller="reservation", router="fastest")
    found = [v for v in record.violations if v[1] == "trip to park without a slot"]
    assert found and found[0][0] == pytest.approx(991.355, abs=1e-3) and found[0][2:] == ("g3_1", "agv-a")


def test_a_segment_granted_against_a_body_is_a_violation(monkeypatch):
    """Seed 54: a ledger that ignores agv-a's holdings of single-lane segments admits a vehicle head-on against its
    body, and the two bodies then lie head-on on the segment."""
    admit = HoldingsLedger.blockers

    def blockers(self, agv, item, among=None):
        found = admit(self, agv, item, among)
        if isinstance(item.resource, Segment) and not item.resource.passing:
            return [holder for holder in found if holder.id != "agv-a"]
        return found

    monkeypatch.setattr(HoldingsLedger, "blockers", blockers)
    kinds = _kinds(run_world(world_spec(54), controller="reservation"))
    assert {"ADMITTED against a body on a segment", "PHYSICAL opposite directions on a segment"} <= kinds


REVERSAL = (8101904, "fastest")
"""A run in which vehicles claim single-lane segments again in a new direction while their bodies still lie on them
as they arrived (the first, agv-g on ``c03~g1_0`` at 30.619). On 0.18.0's layer agv-c did so on ``g0_2~g1_0`` at
471.171 while agv-g asked for the segment the other way, which before the both-directions state of spec §7.2 was
granted and laid the two bodies head-on; on fleets, buffers and requests no vehicle asks for a segment against a body
that reverses on it, here or in the 4,500 reservation runs searched for one (plan 1c, Task 13)."""


def _undone(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rule undone: a grant never leaves a holder in the both-directions state. The state is cleared after the
    grant's ``traffic.reserved``, so the monitor sees it at that event: a re-claim whose body leaves the segment before
    the next event is not seen by the check of recorded directions."""
    take = HoldingsLedger.take

    def never(self, agv, items):
        take(self, agv, items)
        self._both.clear()

    monkeypatch.setattr(HoldingsLedger, "take", never)


REFUSED = (4412263, "fastest")
"""A second such run (the first re-claim, agv-a on ``c03~c04`` at 61.807). On 0.18.0's layer the rule refused agv-g an
admission against agv-d's body on ``g1_1~g2_2`` at 314.707; here no vehicle asks for one."""


@pytest.mark.parametrize(
    ("seed", "router", "first"),
    [(*REVERSAL, (30.619, "c03~g1_0", "agv-g")), (*REFUSED, (61.807, "c03~c04", "agv-a"))],
)
def test_with_the_rule_undone_the_monitor_reports_a_body_against_its_recorded_direction(
    monkeypatch, seed, router, first
):
    """With the rule undone the check of recorded directions against bodies fires from the first re-claim of the run,
    and only it: no vehicle is admitted against a body, so no physical conflict follows."""
    _undone(monkeypatch)
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert {violation[1] for violation in record.violations} == {"LEDGER recorded direction against the body"}
    at, segment, agv = first
    assert record.violations[0][0] == pytest.approx(at, abs=1e-3) and record.violations[0][2:4] == (segment, agv)


@pytest.mark.parametrize(("seed", "router"), [REVERSAL, REFUSED])
def test_a_run_where_a_vehicle_reverses_on_a_segment_admits_no_vehicle_against_its_body(seed, router):
    """Both runs reach their end with no violation; vehicles reverse on segments in them (above)."""
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert record.failure is None and record.quiescent and not record.violations


def _monitor_of_claimed_again_twice() -> tuple[TravelWorld, random_worlds.Monitor]:
    """The world of a segment claimed again twice (``traffic_support.claimed_again_twice``) with the whole monitor of
    ``random_worlds``, built by its own constructor from a spec that describes that world: the graph, the capacities
    of U and V, the vehicles (3 m, a profile with limits) and the derived corridor. The monitor sees the run from
    activation on; the world has no zone, charger or parking area."""
    w, _ = claimed_again_twice()
    kind = w.agvs["A"].agv_type
    spec = random_worlds.WorldSpec(
        seed=0,
        nodes=tuple((node.id, node.x, node.y) for node in w.fleet.graph.nodes),
        arcs=tuple(
            random_worlds.ArcSpec(a, b) for a, b in (("U", "V"), ("V", "W"), ("W", "Q"), ("W", "K"), ("K", "U"))
        ),
        block_length=None,
        capacities=(("U", 2), ("V", 2)),
        zones=(),
        derive_corridors=True,
        hold_back_dead_ends=False,
        priority=False,
        skus=(),
        chargers=(),
        parking=(),
        fleets=(
            random_worlds.FleetSpec(
                name="F",
                vehicle=random_worlds.VehicleSpec(
                    "cart", ("trapezoidal", 2.0, 0.8, 0.4), kind.battery_capacity, kind.length, kind.min_gap
                ),
                agvs=tuple((agv.id, agv.current_node.id) for agv in w.agvs.values()),
                warehouses=(),
                chargers=False,
                parking=False,
                orders=(),
            ),
        ),
    )
    built = random_worlds.BuiltWorld(w.env, spec, w.controller, (w.fleet,), w.agvs, (), ())
    return w, random_worlds.Monitor(built)


def test_the_monitor_takes_the_body_as_it_arrived_from_its_entry_at_the_re_claim():
    """The scenario of a segment claimed again twice (`test_travel`): A, in the state on ``U~V`` since its re-claim
    backward at 10.0, is granted the segment forward at 20.0, the direction its body lies in, and stays in the state
    until 21.118 (Ruling A3-n). The whole monitor runs on the events of that world: no violation, and its own admission
    test for B on ``U~V`` gives the ledger's blockers at every event."""
    w, monitor = _monitor_of_claimed_again_twice()
    controller = w.controller
    item = next(
        item for item in controller.network.leg(w.nodes["U"], w.nodes["V"]) if isinstance(item.resource, Segment)
    )
    differ = []

    def on(event):
        mine = monitor._blockers("B", ("segment", "U~V", "forward"))
        theirs = [holder.id for holder in controller.ledger.blockers(w.agvs["B"], item)]
        if mine != theirs:
            differ.append((float(w.env.now), mine, theirs))

    w.env.bus.subscribe(on, "*")  # after the monitor's own subscription: it has seen each event first
    w.env.run()
    assert monitor.checked > 0 and monitor.violations == [] and differ == []
    assert [e.t for e in w.of(logistics_events.TrafficWaitEnded, agv="B")] == [pytest.approx(21.118, abs=1e-3)]


def test_a_state_that_ends_when_the_segment_is_granted_again_is_a_violation(monkeypatch):
    """A ledger that ends the state when its holder is granted the segment again, against spec §7.2 (Ruling A3-n): at
    20.0 A's body still lies on ``U~V`` as it arrived before its re-claim, so it must still be in the state; the check
    of recorded directions reports it."""
    take = HoldingsLedger.take

    def ends_at_the_grant(self, agv, items):
        ending = [
            item.resource
            for item in items
            if isinstance(item.resource, Segment) and agv in self.both_directions(item.resource)
        ]
        take(self, agv, items)
        for resource in ending:
            self._both[resource].pop(agv, None)

    monkeypatch.setattr(HoldingsLedger, "take", ends_at_the_grant)
    w, monitor = _monitor_of_claimed_again_twice()
    w.env.run()
    assert [v[:4] for v in monitor.violations] == [(20.0, "LEDGER recorded direction against the body", "U~V", "A")]


def _state_ends_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """The executor reports every segment a grant lifts out of the trail as cleared at the grant."""
    granted = travel._Trip._granted

    def at_once(self, request):
        granted(self, request)
        segments = [resource for resource in self.lifted if isinstance(resource, Segment)]
        if segments:
            self.controller.cleared(self.agv, segments)

    monkeypatch.setattr(travel._Trip, "_granted", at_once)


def _no_end_at_the_old_clear_point(monkeypatch: pytest.MonkeyPatch) -> None:
    """The executor releases at clear points as before the rule and never reports the old clear point of a segment
    claimed again: the state lasts until the holder's own leg, a rest with room, or a release."""

    def release(self, trail, resources):
        resources = [resource for resource in resources if resource in trail.entries]
        if resources:
            for resource in resources:
                del trail.entries[resource]
            self.controller.release(self.agv, resources)

    monkeypatch.setattr(travel._Trip, "_release", release)


def _cleared_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """The controller ignores ``cleared``: the state lasts until a release."""
    monkeypatch.setattr(ReservationController, "cleared", lambda self, agv, resources: None)


def _state_unread(monkeypatch: pytest.MonkeyPatch) -> None:
    """The state is recorded, but admission does not read it."""
    blockers = HoldingsLedger.blockers

    def unread(self, agv, item, among=None):
        both, self._both = self._both, {}
        try:
            return blockers(self, agv, item, among)
        finally:
            self._both = both

    monkeypatch.setattr(HoldingsLedger, "blockers", unread)


def _state_on_passing_segments(monkeypatch: pytest.MonkeyPatch) -> None:
    """A segment with ``passing`` claimed again in a new direction is put in the state too (against Ruling A3-f)."""
    take = HoldingsLedger.take

    def passing(self, agv, items):
        held = [item.resource for item in items if item.resource in self.held(agv)]
        take(self, agv, items)
        for resource in held:
            if isinstance(resource, Segment) and resource.passing:
                self._both.setdefault(resource, {})[agv] = None

    monkeypatch.setattr(HoldingsLedger, "take", passing)


@pytest.mark.parametrize(
    ("mutant", "run", "first"),
    [
        (_state_ends_at_once, REVERSAL, "LEDGER recorded direction against the body"),
        (_no_end_at_the_old_clear_point, REVERSAL, "LEDGER both directions outlived the body"),
        (_cleared_ignored, REVERSAL, "LEDGER both directions outlived the body"),
        (_state_on_passing_segments, (9936000, "shortest"), "LEDGER both directions on a passing segment"),
    ],
)
def test_a_both_directions_state_that_is_wrong_is_a_violation(monkeypatch, mutant, run, first):
    """A state that ends at once fails the check of recorded directions against bodies; one that never ends at the old
    clear point, or that the controller never ends, outlives the body; and a state on a segment with ``passing`` is
    reported as such."""
    mutant(monkeypatch)
    record = run_world(world_spec(run[0]), controller="reservation", router=run[1])
    kinds = [violation[1] for violation in record.violations]
    assert kinds and kinds[0] == first


def test_a_both_directions_state_that_admission_does_not_read_lets_a_second_holder_in(monkeypatch):
    """The world of a segment claimed again twice with the whole monitor: when admission does not read the state, B
    is granted ``U~V`` at 20.5 while A, in the state since its re-claim, still holds it, and the monitor reports a
    second holder of a segment in the state. The traffic invariants of that world, which assert the same, are switched
    off so that the run goes on."""
    _state_unread(monkeypatch)
    monkeypatch.setattr(TrafficInvariants, "__call__", lambda self, event: None)
    w, monitor = _monitor_of_claimed_again_twice()
    w.env.run()
    assert monitor.violations[0][:4] == (20.5, "LEDGER both directions with another holder", "U~V", "A")


REPLACED = {
    (7702388, "shortest"): (9933246, "shortest"),
    (8103231, "shortest"): (9933008, "shortest"),
    (7701490, "fastest"): (9933024, "fastest"),
    (4100399, "congestion"): (9936628, "congestion"),
    (4102230, "shortest"): (9933017, "shortest"),
    (4103675, "fastest"): (9933172, "fastest"),
    (4106591, "shortest"): (9933023, "shortest"),
    (4106711, "congestion"): (9933263, "congestion"),
    (4109857, "fastest"): (9933174, "fastest"),
    (4109857, "congestion"): (9933276, "congestion"),
    (500064, "congestion"): (9933187, "congestion"),
    (4310551, "congestion"): (9933031, "congestion"),
    (4312795, "shortest"): (9933041, "shortest"),
    (4315085, "fastest"): (9933475, "fastest"),
    (4316274, "shortest"): (9933087, "shortest"),
    (4410006, "shortest"): (9933142, "shortest"),
    (4410659, "fastest"): (9933041, "fastest"),
    (4410659, "shortest"): (9933222, "shortest"),
    (4411325, "congestion"): (9933295, "congestion"),
    (4411943, "congestion"): (9933336, "congestion"),
    (500198, "fastest"): (9933368, "fastest"),
}
"""The hole runs that no longer reach their end on fleets, buffers and requests, each replaced by a fresh run from
9933000 on under the same router (plan 1c, Task 13). All twenty fail with a deadlock no resolution breaks, which the
battery mapping does not touch. A replacement reaches its end under ``ReservationController`` and needs the fix of its
hole: with that fix undone it ends with an open wait that carries no report
(:func:`test_a_replacement_hole_run_needs_the_fix_of_its_hole`). Hole A was fixed by the check of the waits with no
review left (``ReservationController._check_asleep``), hole R by the cascade of a stuck report to the waits behind
(``_report_stuck``); the two cover each other, so a run of hole R is chosen that reports with both undone. Among
seeds 9933000 to 9933359 (1,080 runs) 39 runs need them: 35 in worlds of ``WaitOnly`` (the check alone undone makes
them report), 4 under ``StandardTrafficPolicy`` (9933162 shortest and congestion, 9933263 and 9933276 congestion: only
both undone); no run needs the cascade alone, and no run that needs the check has a gate waiver (9933164 fastest, the
only waiver with waits open at the end, needs neither). The replacements are taken from those 39, distinct seeds but
one (9933041, under two routers). Task 20: the whole-run battery rule (`battery_mapping`) changes world 9933162, whose
congestion run no longer shows the case; 4100399 congestion is replaced by 9936628 congestion, a world of ``WaitOnly``
that reports only with both fixes undone, as no other run under the congestion router of seeds 9933000 to 9933999 and
9936500 to 9937299 under ``StandardTrafficPolicy`` does but 9933263 and 9933276, taken. The census above was taken
under the mapping of Task 13: six more replacement worlds are mapped for the whole run since Task 20 (9933008,
9933041, 9933172, 9933222, 9933293, 9933336); their runs changed and still show their case. W63 (the give-ups of
rest and make-way moves count against the policy's bound) makes 500198 fastest fail with ``deadlock`` at 292.333:
``agv-c``'s make-way moves give up at 79.747, 99.935 and 178.307 with no move arriving and no mission concluded
between, so its make-way move of 180.558 is offered no give-up and the run takes another course. It is replaced by
9933368 fastest, the first run under the fastest router from 9933000 on whose seed no other replacement uses that
needs the fixes (a world of ``WaitOnly``, which reports with the check alone undone); no run under
``StandardTrafficPolicy`` and the fastest router of seeds 9933000 to 9933699 does. W68 (the retry rule of the stock rest
slots) changes 9933293 fastest, which reaches its end but no longer reports an open wait with the fixes undone; 4315085
fastest is replaced by 9933475 fastest, the first run under the fastest router from 9933000 on that needs the fixes and
whose seed no other replacement uses (a world of ``WaitOnly``)."""


def _hole(run):
    return REPLACED.get(run, run)


GATE_WAIVER = [_hole((7702388, "shortest"))]
"""The run that ended with a wait left stuck and unreported after a gate waiver (hole A of audit (i)) until the check
of the waits with no review left (traffic spec §7.9), or its replacement (:data:`REPLACED`)."""
BEHIND_A_REPORTED_WAIT = [
    _hole(run)
    for run in (
        (8102359, "congestion"),
        (8103231, "shortest"),
        (100281, "shortest"),
        (100281, "fastest"),
        (7700058, "shortest"),
        (7700058, "fastest"),
        (7700058, "congestion"),
        (7701490, "fastest"),
        (4100399, "congestion"),
        (4102230, "shortest"),
        (4103675, "fastest"),
        (4106591, "shortest"),
        (4106711, "congestion"),
        (4109344, "shortest"),
        (4109857, "fastest"),
        (4109857, "congestion"),
    )
]
"""The runs that ended with a wait behind a reported wait, stuck and unreported (hole R of audit (i)), pinned by the
strict monitor before the fix, or their replacements (:data:`REPLACED`)."""
FOUND_SINCE = [
    _hole(run)
    for run in (
        (4300647, "fastest"),
        (4301217, "shortest"),
        (500064, "congestion"),
        (500198, "fastest"),
        (4310551, "congestion"),
        (4312795, "shortest"),
        (4315085, "fastest"),
        (4316274, "shortest"),
        (4320963, "congestion"),
        (4317874, "shortest"),
        (4317874, "fastest"),
        (4317874, "congestion"),
        (4410006, "shortest"),
        (4410659, "fastest"),
        (4410659, "shortest"),
        (4411303, "shortest"),
        (4411325, "congestion"),
        (4411943, "congestion"),
        (4412497, "fastest"),
    )
]
"""Runs of hole R found by the later tasks and reviews of Assignment 3, each ending with an open wait with no report
before the fix, or their replacements (:data:`REPLACED`)."""


def assert_hole_run(seed, router):
    """The hole run reaches its end, quiescent and with no violation, so the check of the open waits at the end
    applies (``Monitor.final``). Returns the record."""
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert record.failure is None and record.quiescent
    assert not record.violations
    return record


@pytest.mark.parametrize(("seed", "router"), GATE_WAIVER)
def test_a_run_with_a_gate_waiver_ends_with_every_open_wait_reported(seed, router):
    assert_hole_run(seed, router)


@pytest.mark.parametrize(("seed", "router"), [*BEHIND_A_REPORTED_WAIT, *FOUND_SINCE])
def test_a_run_with_a_wait_behind_a_reported_wait_ends_with_every_open_wait_reported(seed, router):
    assert_hole_run(seed, router)


def _without_the_check_of_sleeping_waits(monkeypatch):
    """Hole A's fix undone: the waits with no review left are never checked."""
    monkeypatch.setattr(ReservationController, "_check_asleep", lambda self: None)


def _without_the_cascade(monkeypatch):
    """Hole R's fix undone: a stuck report reaches no wait behind it."""
    monkeypatch.setattr(
        ReservationController, "_report_stuck", lambda self, waiting, blockers: self._report_one(waiting, blockers)
    )


@pytest.mark.parametrize(("replaced", "run"), sorted(REPLACED.items()))
def test_a_replacement_hole_run_needs_the_fix_of_its_hole(monkeypatch, replaced, run):
    """With the fix of its hole undone (the check of the sleeping waits for hole A; that check and the cascade for hole
    R, which cover each other) the replacement ends with an open wait that carries no report; with the fixes it is
    clean (above)."""
    _without_the_check_of_sleeping_waits(monkeypatch)
    if replaced != (7702388, "shortest"):
        _without_the_cascade(monkeypatch)
    record = run_world(world_spec(run[0]), controller="reservation", router=run[1])
    assert record.failure is None and "open wait with no report" in _kinds(record)


EAGER_UNSEEN = {
    (8102359, "congestion"),
    (100281, "shortest"),
    (100281, "fastest"),
    (7700058, "shortest"),
    (7700058, "fastest"),
    (7700058, "congestion"),
    (4109344, "shortest"),
    (4301217, "shortest"),
    (4317874, "shortest"),
    (4317874, "fastest"),
    (4317874, "congestion"),
    (4412497, "fastest"),
    *(run for run in REPLACED.values() if run not in {(9933263, "congestion"), (9933276, "congestion")}),
}
"""Hole runs in which the eager stuck rule below does not show its fault: twelve runs kept from 0.18.0, which run
differently on fleets, buffers and requests, and the nineteen replacements in worlds of ``WaitOnly``. The two
replacements under ``StandardTrafficPolicy`` show it, with three kept runs (Task 20: 9933162 congestion, the third, is
replaced by 9936628 congestion, of ``WaitOnly``; W63: the kept 500198 fastest, the fourth, is replaced by 9933368
fastest, of ``WaitOnly``)."""


@pytest.mark.parametrize(
    ("seed", "router"),
    [run for run in (*GATE_WAIVER, *BEHIND_A_REPORTED_WAIT, *FOUND_SINCE) if run not in EAGER_UNSEEN],
)
def test_a_controller_that_reports_waits_stuck_too_eagerly_does_not_clear_the_hole_runs(monkeypatch, seed, router):
    """A wrong fix of the holes: the stuck rule applied to a wait's own blockers only reports the waits of these runs,
    but at instants when a wait behind a blocker is blocked by an AGV that moves or serves. The monitor reports that,
    so none of these runs comes out clean."""
    _stuck_on_direct_blockers_only(monkeypatch)
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert "stuck report of a wait that reaches a blocker not at rest" in _kinds(record)


@pytest.mark.parametrize(("seed", "controller", "router"), sorted(SAFETY))
def test_a_run_of_the_safety_check_returns_with_no_violation(seed, controller, router):
    spec = world_spec(seed)
    record = run_world(spec, controller=controller, router=router)
    features, failure, digest = SAFETY[seed, controller, router]
    found = None if record.failure is None else (record.failure[0], round(record.failure[1], 3))
    assert found == failure and record.quiescent is (failure is None)
    assert not record.violations
    assert record.fingerprint.digest == digest
    assert features <= exercised(spec, record.events) <= present(spec) | NOT_IN_A_SPEC


@pytest.mark.parametrize(
    ("seed", "router", "victim", "at"),
    [(100014, "shortest", "agv-g", 486.861), (100076, "shortest", "agv-d", 606.453)],
)
def test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move(seed, router, victim, at):
    """At one instant the first round of a deadlock stages a step aside of `victim`, and the set left is unresolved:
    the run fails there (design §5.7). The staged step aside never runs, and ``run.failed`` is the last event. 100014
    replaced 100059 (``agv-a`` at 516.902) when ``NearestParking`` left a vehicle that has just made way where it stands
    (D1): 100059 shortest now reaches its end."""
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert record.failure is not None and (record.failure[0], round(record.failure[1], 3)) == ("deadlock", at)
    assert not record.violations
    events = [(kind, dict(fields)) for kind, fields in record.events]
    t = record.failure[1]
    reports = [
        (f["victim"], f["action"]) for kind, f in events if kind is logistics_events.TrafficDeadlock and f["t"] == t
    ]
    assert reports[0] == (victim, "step_aside") and reports[-1] == (None, "unresolved")
    assert events[-1][0] is RunFailed
    stepped = [f for kind, f in events if kind is logistics_events.AgvRouted and f["agv"] == victim and f["t"] == t]
    assert not [f for f in stepped if f["reason"] == "step_aside"]


def test_the_moves_of_a_vehicle_give_up_to_the_bound_and_the_run_reaches_its_end():
    """W63: in 100540 congestion the make-way moves of ``agv-a`` give up at 210.404, 246.910 and 617.376, with no move
    arrived and no mission concluded between (the give-ups at 613.320 and 621.432 are its mission's, counted on the
    mission); the deadlock of 625.488 offers its next make-way move no give-up and is resolved by ``bot-y`` stepping
    aside, and the run reaches its end. With the give-ups of moves not counted the run fails with ``deadlock`` at
    637.7. Until a charge's travel could give up (D2 of the investigation of the deadlock share) this test ran 100381
    congestion, the world of finding 1 (``agv-f``'s rest moves given up at 969.106, 1029.389 and 1032.997, then the
    deadlock of 1065.834 resolved by ``bot-y``); there ``agv-b``'s charge travel now gives up at 393.248 and the run
    takes another course, which reaches its end with or without the count."""
    record = run_world(world_spec(100540), controller="reservation", router="congestion")
    assert record.failure is None and record.quiescent and not record.violations
    reports = [
        (round(f["t"], 3), f["victim"], f["action"])
        for kind, f in ((kind, dict(fields)) for kind, fields in record.events)
        if kind is logistics_events.TrafficDeadlock
    ]
    assert [t for t, victim, action in reports if (victim, action) == ("agv-a", "give_up")] == [
        210.404,
        246.91,
        613.32,
        617.376,
        621.432,
    ]
    assert (625.488, "bot-y", "step_aside") in reports


def test_world_9930742_under_the_standard_policy_parks_no_vehicle_that_has_just_made_way_and_returns(monkeypatch):
    """D1 of the investigation of the deadlock share: world 9930742 draws ``WaitOnly``; under ``StandardTrafficPolicy``
    and the fastest router its run did not return. From 557 on, ``NearestParking`` sent each vehicle that made way back
    to the area ``P1`` on ``g0_2`` it had been moved away from, where the vehicles beside it, longer than a block, had
    to make way again: a rest move every 13.5 s, with no deadlock and no failure (10,925 events by 4000). A vehicle idle
    at the end of a make-way move that may stay is no longer sent to park: the run returned at 663.093, with 1,952
    events, as the investigation measured. Under W68 a vehicle that may stay is not decided again at the end of any
    rest or make-way move, which removes the loop without ``NearestParking``'s own guard: the run returns at 733.755,
    with 2,035 events, as the retry-rule report forecast."""
    monkeypatch.setattr(random_worlds, "traffic_policy", lambda seed: StandardTrafficPolicy())
    record = run_world(world_spec(9930742), controller="reservation", router="fastest", until=1500.0)
    assert record.failure is None and record.quiescent and not record.violations
    assert len(record.events) == 2035
    assert round(max(dict(fields)["t"] for _, fields in record.events), 3) == 733.755


def test_a_charge_travel_of_100019_gives_up_keeping_its_place_and_the_run_reaches_its_end():
    """D2 of the investigation of the deadlock share: in 100019 congestion ``agv-f``, on its way to the station ``C0``
    on ``s14``, steps aside for ``agv-a`` until its resolutions run out; at 513.599 the policy offers it ``GiveUp``. A
    charge's travel could not give up, and the run failed there with ``deadlock``. It now gives up, keeps its reserved
    place and stands in ``CHARGING_WAIT``, is moved out of the way to ``c05`` at once, goes on to the station at the end
    of that move (519.161) and charges from 525.254; the run reaches its end at 834.898, as the investigation measured
    with the switch."""
    record = run_world(world_spec(100019), controller="reservation", router="congestion")
    assert record.failure is None and record.quiescent and not record.violations
    events = [(kind, dict(fields)) for kind, fields in record.events]
    assert (513.599, "agv-f", "give_up") in [
        (round(f["t"], 3), f["victim"], f["action"]) for kind, f in events if kind is logistics_events.TrafficDeadlock
    ]
    assert 513.599 in _instants(record, logistics_events.AgvStateChanged, "agv-f", state="CHARGING_WAIT")
    assert 513.599 in _instants(record, logistics_events.AgvRouted, "agv-f", reason="make_way", destination="c05")
    assert 519.161 in _instants(record, logistics_events.AgvRouted, "agv-f", reason="charging", destination="s14")
    started = min(t for t in _instants(record, logistics_events.ChargingStarted, "agv-f") if t > 513.599)
    asked = (logistics_events.ChargingReserved, logistics_events.ChargingRequested)
    assert not [f for kind, f in events if kind in asked and f["agv"] == "agv-f" and 513.599 <= f["t"] <= started]
    assert started == 525.254 and round(max(f["t"] for _, f in events), 3) == 834.898


# --- the instant a failure cuts (design §5.7) ----------------------------------------------------------------------


def _closed_at_failure(monkeypatch):
    """Record each monitor that closes a failure instant, with the failure."""
    closed = []
    at_failure = random_worlds.Monitor.at_failure

    def recording(self, failure):
        closed.append((self, failure))
        at_failure(self, failure)

    monkeypatch.setattr(random_worlds.Monitor, "at_failure", recording)
    return closed


def test_the_monitor_finds_the_deadlock_a_failure_reports(monkeypatch):
    """Safety run 100040 fails with an unresolved deadlock at 242.798: the monitor closes that instant, and the set the
    failure names is a standing unresolved report of AGVs whose open waits its own reduction finds deadlocked."""
    closed = _closed_at_failure(monkeypatch)
    record = run_world(world_spec(100040), controller="reservation", router="fastest")
    assert record.failure is not None and record.failure[0] == "deadlock" and not record.violations
    ((monitor, failure),) = closed
    ids = tuple(sorted(failure.diagnosis.vehicles))
    assert len(ids) >= 2 and ids in monitor.standing
    assert monitor._deadlocked({agv: monitor.waits[agv].items for agv in ids}) == set(ids)


def test_a_deadlock_failure_with_no_report_is_a_violation_at_the_failure(monkeypatch):
    """The same run with every unresolved ``traffic.deadlock`` dropped: the deadlock that fails the run is reported to
    nobody (and the replay misses the event's deltas). Nothing follows the failure, so only the closing check of its
    instant can see that: the deadlock is not reported, it is left at the end of the instant, and the failure's
    deadlock is not the monitor's."""
    _deadlock_reports_changed(monkeypatch, lambda event: None if event.action == "unresolved" else event)
    record = run_world(world_spec(100040), controller="reservation", router="fastest")
    assert record.failure is not None and record.failure[0] == "deadlock"
    closing = {violation[1] for violation in record.violations if not violation[1].endswith("replay differs")}
    assert closing == {
        "deadlock not reported",
        "deadlock left at the end of the instant",
        "deadlock of the failure not found by the monitor",
    }
    assert {violation[0] for violation in record.violations if violation[1] in closing} == {record.failure[1]}


def _fail_at_the_first_trip_to_park(monkeypatch):
    """The run fails at the instant of the first move to a parking area, after the move is routed (a process started
    with it fails at the same instant)."""
    send = Fleet.send

    def cut(env):
        yield env.timeout(0)
        fail(env, "stalled", "cut at a trip to park", Diagnosis(time=float(env.now)))

    def cutting(self, agv, target, purpose):
        if isinstance(target, ParkingArea) or any(area.node == target for area in self.parking_areas):
            self.env.process(cut(self.env))
        return send(self, agv, target, purpose)

    monkeypatch.setattr(Fleet, "send", cutting)


@pytest.mark.parametrize(
    ("seed", "controller", "at", "node", "agv"),
    [(619, "free", 47.521, "g0_0", "agv-a"), (26, "reservation", 158.079, "g0_0", "agv-e")],
)
@pytest.mark.parametrize("slots", [True, False])
def test_a_trip_to_park_without_a_slot_at_the_failure_instant_is_a_violation(
    monkeypatch, seed, controller, at, node, agv, slots
):
    """The runs of the trips to park without a slot above, failed at the instant of their first trip to park: with
    the slots taken there is no violation; without, the closing check of the failure instant reports the trip, as the
    end of the instant does in the run that goes on."""
    _fail_at_the_first_trip_to_park(monkeypatch)
    if not slots:
        _no_slot_ever_taken(monkeypatch)
    record = run_world(world_spec(seed), controller=controller, router="shortest")
    assert record.failure is not None and record.failure[0] == "stalled"
    assert record.failure[1] == pytest.approx(at, abs=1e-3)
    if slots:
        assert not record.violations
    else:
        assert record.violations == ((record.failure[1], "trip to park without a slot", node, agv),)
