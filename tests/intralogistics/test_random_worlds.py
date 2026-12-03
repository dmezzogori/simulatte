"""The random worlds of ``random_worlds.py``: a deterministic description, runs that reproduce the fingerprints pinned
while both modes existed, a monitor that detects a violation."""

from __future__ import annotations

import dataclasses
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
from simulatte.intralogistics.fleet import FleetCoordinator
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.network import Segment
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic import Disposition
from simulatte.intralogistics.traffic_holdings import HoldingsLedger
from simulatte.intralogistics.travel import TravelOutcome
from tests.intralogistics import random_worlds
from tests.intralogistics.traffic_support import TravelWorld
from tests.intralogistics.traffic_support import legacy_claimed_again_twice as claimed_again_twice
from tests.intralogistics.random_worlds import (
    FEATURES,
    exercised,
    present,
    ample,
    run_world,
    world_spec,
)

ROOT = Path(__file__).resolve().parents[2]
NOT_IN_A_SPEC = {"a traffic wait", "a stuck wait", "a deadlock", "a make-way move"}
EXERCISED = {
    26: {"charging", "a hold-back zone reserved", "the second fleet moves"},
    88: {"a zone held by two", "a recorded length traversed", "a block piece traversed", "an order cancelled"},
    182: {"charging", "the second fleet moves", "a node of capacity 2 held by two", "parking entered"},
    236: {"charging", "a block piece traversed", "a one-way arc traversed", "a make-way move"},
    272: {"a passing segment held by two", "a recorded length traversed"},
}
"""Five worlds and some of what their run under ``ReservationController`` and the default router exercises."""
FAILED = {
    26: ("battery_depleted", 288.874),
    182: ("deadlock", 381.973),
    236: ("deadlock", 739.746),
    272: ("battery_depleted", 291.151),
}
"""How the runs of :data:`EXERCISED` that do not run to their end fail: kind and instant (design §5.7). Their batteries
are low, and without the charging diversions and the stranding of the travels they ran with until the energy and
failure rules, two of them empty a battery and two meet a deadlock that no resolution breaks."""
FINGERPRINTS = {
    26: "f5211b02b269f0ac4481ea4e0887e4c2376664f290af552f34a02d39e2b40fc9",
    88: "5441f430e5be37570d71fcbbfd28b5cf23b8f2646ebca94625dc00b859d68705",
    182: "cadae6a23959b0ff286078199e048a6b0cd78d9dd8e5c9e510984c20265baccc",
    236: "68b839d87502c2f47d3940c3e5579fdd2568ed6f7cbacb0d8ab551685f093bb1",
    272: "589f4df51908b9db8e1dae28bd2dd4f1a3da8f55352004895ce0578a159c4729",
}
"""``env.fingerprint()`` of the runs of the tests below, pinned at the last commit with explicit mode (e4afae4), where
the run built with concrete objects and the run built through the layout gave equal run records. All are pinned again
for the vehicle's ``wait`` and ``route`` (studio map spec §6.2): with those two fields projected out of the digest (as
presentation fields), each run gives its previous pin. All are pinned again for the capacities and the traffic counters
(§6.4, §6.6: ``agv.battery_capacity``, ``parking_area.capacity``, ``charging_station.slots``, the ``fleet`` counters
``waits``, ``stuck_waits``, ``deadlocks``), in the same way. The four of :data:`FAILED` are pinned again for the energy
and failure rules (design §5.7), with their runs up to the failure, and again when a failed run stopped at its failure;
88, whose batteries never run low, keeps its pin. All are pinned again for the eight vehicle states (design W19): with
the old state names mapped to the new ones and the new state changes left out (into and out of ``TRAFFIC_WAIT``,
``CHARGING_WAIT`` to ``CHARGING``), every event of each run is the one of its previous run. All are pinned again for the
fleet layer's state (the vehicle's ``mission`` and ``queue``, the places ``reserved`` of parking areas and stations, the
station's ``queue``): every event of each run is the one of its previous run."""


SAFETY = {
    (100017, "reservation", "shortest"): (
        {"a passing segment held by two", "a deadlock"},
        ("battery_depleted", 1179.271),
        "1462ea01a69a6c5bae31baa7b1062790ac2e5f035a4775226d2263e8a4cc9c6f",
    ),
    (100039, "reservation", "congestion"): (
        {"a zone held by two", "a deadlock", "charging"},
        ("battery_depleted", 396.785),
        "458bf45f824c13a142baa01dd6862bab10ad51a9d74477c09f10788d595f1712",
    ),
    (100083, "reservation", "fastest"): (
        {"a zone held by two", "charging"},
        ("battery_depleted", 321.627),
        "fcfb0ab75a6ada63be94b25256636d167af71e6cc1fa77cac44434b9e6438741",
    ),
    (100040, "reservation", "fastest"): (
        {"a deadlock"},
        ("deadlock", 242.798),
        "522014bfd8cd3e52b6f3b23f2e120d7ad81e5b00533d53e63da3e4f023590a34",
    ),
    (100045, "free", "fastest"): (
        {"a passing segment traversed", "parking entered", "charging", "the second fleet moves"},
        ("battery_depleted", 487.968),
        "84443a3b8bfd4ade72c44a288e0c72b3ec521a410f2769ae33883b5bed4f4f0a",
    ),
}
"""Five runs of the safety check (`benchmarks/layout_safety.py`, spec §8.4), by (seed, controller, router): what each
exercises, the failure that ends it (design §5.7) and its ``env.fingerprint()``, pinned again for the vehicle's
``wait`` and ``route``, then for the capacities and the traffic counters (as :data:`FINGERPRINTS`), then for the energy
and failure rules (twice, as :data:`FINGERPRINTS`). 100040 is pinned again when the bound on give-ups moved to the
traffic policy (design W43): every event of its run is the same, but a member whose order reached the bound is no
longer offered a give-up, so it is not among the ``victims_tried`` of the failure. All five are pinned again for the
eight vehicle states, in the same way as :data:`FINGERPRINTS`, and again for the fleet layer's state (as
:data:`FINGERPRINTS`); for 100045 also because idle power drains while a vehicle waits for a station's slot (design
W48): its ``agv-g`` waits in ``CHARGING_WAIT`` from 264.154 to 294.604 and charges from a lower level, and the failure
is the same. Together they exercise charging, a zone and a passing segment held by two, a deadlock, and both failure
kinds, which the monitor checks up to the failure."""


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


def test_no_world_has_two_nodes_at_one_position():
    for seed in range(200):
        positions = [(x, y) for _, x, y in world_spec(seed).nodes]
        assert len(set(positions)) == len(positions), seed


def test_every_world_has_vehicles_in_every_fleet():
    for seed in range(1000):
        fleets = world_spec(seed).fleets
        assert len(fleets[0].agvs) >= 2 and all(fleet.agvs for fleet in fleets), seed


@pytest.mark.parametrize("seed", sorted(EXERCISED))
def test_a_world_reproduces_the_run_both_modes_agreed_on(seed):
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


NO_SCAN_SEED = 9931677
"""A world whose run under the shortest-distance router reaches its end with an open wait that a release unblocked, when
releases do not scan: the run of 2000255 used before now ends in an unresolved deadlock (design §5.7)."""


@pytest.mark.parametrize(
    ("patch", "seed", "router"),
    [
        (_suppress_stuck_reports, 26, "shortest"),
        # A grant never came: releases do not scan.
        (_no_scan_after_a_release, NO_SCAN_SEED, "shortest"),
    ],
)
def test_an_open_wait_with_no_report_is_a_violation(monkeypatch, patch, seed, router):
    """The check at the end of a run that ran to it. World 26 runs with ample batteries: its own empty one ends it
    first (design §5.7)."""
    patch(monkeypatch)
    record = run_world(ample(world_spec(seed)), controller="reservation", router=router)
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
    """The slot of a trip to park is given back as soon as it is taken: the AGV travels to the node without it."""
    take = FleetCoordinator._take_slot

    def take_and_give_back(self, agv, target):
        taken = take(self, agv, target)
        if taken and any(area.node == target for area in self._slots.get(agv, ())):
            self._release_slots(agv, target)
        return taken

    monkeypatch.setattr(FleetCoordinator, "_take_slot", take_and_give_back)


def _every_slot_given_back_twice(monkeypatch):
    """Every give-back emits `parking.left` twice, the second for a slot that is no longer held."""
    leave = ParkingArea.leave

    def twice(self, agv):
        leave(self, agv)
        self.env.emit(logistics_events.ParkingLeft(area=self.id, agv=agv.id, deltas=Deltas.build().done()))

    monkeypatch.setattr(ParkingArea, "leave", twice)


AMPLE = {
    _report_unresolved_instead_of_stuck,
    _stuck_reported_with_no_blocker,
    _stuck_reported_with_dispositions_swapped,
    _stuck_reported_twice,
    _stuck_reported_with_an_unknown_blocker,
}
"""The mutants whose fault world 26 shows only after its own battery runs out: they run it with ample batteries
(design §5.7)."""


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
            88,
            "shortest",
            "parking slot given back during a travel to the area's node",
        ),
        (_every_slot_given_back_twice, 88, "shortest", "parking slot given back that was not held"),
    ],
)
def test_a_wrong_or_missing_traffic_report_is_a_violation(monkeypatch, patch, seed, router, kind):
    """What a `traffic.wait_stuck` or a `traffic.deadlock` says is checked at its event, and every deadlock is
    reported, by the monitor's own reading of the events and of the replayed holdings."""
    patch(monkeypatch)
    spec = ample(world_spec(seed)) if patch in AMPLE else world_spec(seed)
    assert kind in _kinds(run_world(spec, controller="reservation", router=router))


def _slot_given_back_after_arrival(monkeypatch, delay):
    """A trip to park that arrives gives its slot back `delay` later, while the AGV rests on the area's node (0: as it
    arrives), instead of when it next departs."""
    travel = FleetCoordinator._idle_travel

    def idle_travel(self, agv, target, purpose="travel"):
        outcome = yield from travel(self, agv, target, purpose)
        if outcome is TravelOutcome.ARRIVED and agv in self._slots:

            def later():
                yield self.env.timeout(delay)
                if agv.current_node == target and agv.state.name == "IDLE":
                    self._release_slots(agv, target)

            self.env.process(later())
        return outcome

    monkeypatch.setattr(FleetCoordinator, "_idle_travel", idle_travel)


@pytest.mark.parametrize(("delay", "at"), [(0.0, 115.340), (5.0, 120.340)])
def test_a_slot_given_back_while_its_agv_rests_parked_is_a_violation(monkeypatch, delay, at):
    """Seed 619 (`FreeFlowController`) with ample batteries (its own empty one ends the run first, design §5.7): agv-a
    arrives on P0's node at 115.3 and rests there, parked; a slot given back then, or 5 later, is reported at that
    instant (spec §7.10: it goes back when the AGV next departs)."""
    _slot_given_back_after_arrival(monkeypatch, delay)
    record = run_world(ample(world_spec(619)), controller="free", router="shortest")
    (found, *_) = [
        v for v in record.violations if v[1] == "parking slot given back while the AGV rests on the area's node"
    ]
    assert found[0] == pytest.approx(at, abs=1e-3) and found[2:] == ("P0", "agv-a")


def _no_slot_ever_taken(monkeypatch):
    """A trip to park takes no slot: the area is asked for room and nothing is entered, so the AGV travels to the
    area's node and rests there without a slot, and no parking event is emitted."""

    def room_only(self, agv, target):
        areas = [area for area in self.parking_areas if area.node == target]
        return not areas or any(area.available_capacity > 0 for area in areas)

    monkeypatch.setattr(FleetCoordinator, "_take_slot", room_only)


@pytest.mark.parametrize(
    ("seed", "controller", "at", "node", "agv"),
    [(619, "free", 86.385, "g0_0", "agv-e"), (88, "reservation", 137.397, "c03", "agv-e")],
)
def test_a_trip_to_park_without_a_slot_is_a_violation_as_it_starts(monkeypatch, seed, controller, at, node, agv):
    """Trips to park that take no slot: the first is reported at the instant the AGV is sent to the parking node (spec
    §7.10: the slot is taken at the decision). With the slots taken, neither run has a violation (above)."""
    _no_slot_ever_taken(monkeypatch)
    record = run_world(world_spec(seed), controller=controller, router="shortest")
    (found, *_) = [v for v in record.violations if v[1] == "trip to park without a slot"]
    assert found[0] == pytest.approx(at, abs=1e-3) and found[2:] == (node, agv)


def test_a_segment_granted_against_a_body_is_a_violation(monkeypatch):
    """Seed 58: a ledger that ignores agv-a's holdings of single-lane segments admits a vehicle head-on against its
    body."""
    admit = HoldingsLedger.blockers

    def blockers(self, agv, item, among=None):
        found = admit(self, agv, item, among)
        if isinstance(item.resource, Segment) and not item.resource.passing:
            return [holder for holder in found if holder.id != "agv-a"]
        return found

    monkeypatch.setattr(HoldingsLedger, "blockers", blockers)
    assert "ADMITTED against a body on a segment" in _kinds(run_world(world_spec(58), controller="reservation"))


REVERSAL = (8101904, "fastest")
"""The run in which agv-c claims ``g0_2~g1_0`` again in its new direction while its body still lies on it as it arrived,
and agv-g asks for the segment the other way at the same instant (471.171): before the both-directions state of spec
§7.2, agv-g was granted it and the two bodies lay head-on on it."""


def _undone(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rule undone: a grant never leaves a holder in the both-directions state. The state is cleared after the
    grant's ``traffic.reserved``, so the monitor sees it at that event: a re-claim whose body leaves the segment before
    the next event is not seen by the check of recorded directions (19 of the 20 re-claims of single-lane segments of
    8101904 `fastest` are reported)."""
    take = HoldingsLedger.take

    def never(self, agv, items):
        take(self, agv, items)
        self._both.clear()

    monkeypatch.setattr(HoldingsLedger, "take", never)


def test_with_the_rule_undone_the_monitor_reports_the_admission_before_the_physical_conflict(monkeypatch):
    """The admission is reported at agv-g's grant (its `traffic.reserved`), three events before agv-g's move starts and
    the bodies meet; no older kind comes before it. The check of recorded directions against bodies fires earlier,
    from the first re-claim of the run (30.6)."""
    _undone(monkeypatch)
    record = run_world(world_spec(REVERSAL[0]), controller="reservation", router=REVERSAL[1])
    kinds = [violation[1] for violation in record.violations]
    older = [kind for kind in kinds if kind != "LEDGER recorded direction against the body"]
    assert older == ["ADMITTED against a body on a segment", "PHYSICAL opposite directions on a segment"]
    admitted = next(v for v in record.violations if v[1] == "ADMITTED against a body on a segment")
    assert admitted[2:] == ("g0_2~g1_0", "agv-c", "forward", "agv-g", "backward")
    physical = next(v for v in record.violations if v[1] == "PHYSICAL opposite directions on a segment")
    assert admitted[0] == physical[0] == pytest.approx(471.171, abs=1e-3)
    assert record.violations[0][1] == "LEDGER recorded direction against the body"
    assert record.violations[0][0] == pytest.approx(30.619, abs=1e-3)


REFUSED = (4412263, "fastest")
"""A run whose fingerprint the rule changes by an admission it refuses: agv-g waits 1.558 s behind agv-d's state on
``g1_1~g2_2``. Before the rule that grant was an admission against agv-d's body (at 314.707) with no physical conflict
after it."""


@pytest.mark.parametrize(("seed", "router"), [REVERSAL, REFUSED])
def test_a_run_where_a_vehicle_reverses_on_a_segment_admits_no_vehicle_against_its_body(seed, router):
    """Both runs now end in a deadlock that no resolution breaks (design §5.7), after the reversal they are kept for;
    the monitor checks them up to the failure."""
    record = run_world(world_spec(seed), controller="reservation", router=router)
    assert record.failure is not None and record.failure[0] == "deadlock" and not record.violations


def test_with_the_rule_undone_an_admission_against_a_body_is_reported_without_a_physical_conflict(monkeypatch):
    """The admission check is the one that sees an admission against a body that no physical conflict follows."""
    _undone(monkeypatch)
    record = run_world(world_spec(REFUSED[0]), controller="reservation", router=REFUSED[1])
    kinds = list(dict.fromkeys(violation[1] for violation in record.violations))
    assert kinds == ["LEDGER recorded direction against the body", "ADMITTED against a body on a segment"]
    (admitted,) = [v for v in record.violations if v[1] == "ADMITTED against a body on a segment"]
    assert admitted[0] == pytest.approx(314.707, abs=1e-3) and admitted[2] == "g1_1~g2_2"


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
        (_state_unread, REVERSAL, "ADMITTED against a body on a segment"),
        (_state_on_passing_segments, (4400003, "shortest"), "LEDGER both directions on a passing segment"),
    ],
)
def test_a_both_directions_state_that_is_wrong_is_a_violation(monkeypatch, mutant, run, first):
    """A state that ends at once fails the check of recorded directions against bodies; one that never ends at the old
    clear point, or that the controller never ends, outlives the body; one that admission does not read lets agv-g in
    against agv-c's body, a second holder of a segment in the state; and a state on a segment with ``passing`` is
    reported as such."""
    mutant(monkeypatch)
    record = run_world(world_spec(run[0]), controller="reservation", router=run[1])
    kinds = [violation[1] for violation in record.violations]
    assert kinds and kinds[0] == first
    if mutant is _state_unread:
        assert "LEDGER both directions with another holder" in kinds


GATE_WAIVER = [(7702388, "shortest")]
"""The run that ended with a wait left stuck and unreported after a gate waiver (hole A of audit (i)) until the check
of the waits with no review left (traffic spec §7.9)."""
BEHIND_A_REPORTED_WAIT = [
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
]
"""The runs that ended with a wait behind a reported wait, stuck and unreported (hole R of audit (i)), pinned by the
strict monitor before the fix."""
FOUND_SINCE = [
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
]
"""Runs of hole R found by the later tasks and reviews of Assignment 3, each ending with an open wait with no report
before the fix."""


HOLE_OUTCOMES = {
    (7702388, "shortest"): ("deadlock", 342.732),
    (8102359, "congestion"): None,
    (8103231, "shortest"): ("battery_depleted", 490.288),
    (100281, "shortest"): None,
    (100281, "fastest"): None,
    (7700058, "shortest"): None,
    (7700058, "fastest"): None,
    (7700058, "congestion"): None,
    (7701490, "fastest"): None,
    (4100399, "congestion"): ("battery_depleted", 704.474),
    (4102230, "shortest"): ("battery_depleted", 699.998),
    (4103675, "fastest"): ("battery_depleted", 15463.699),
    (4106591, "shortest"): ("battery_depleted", 435.634),
    (4106711, "congestion"): ("battery_depleted", 610.219),
    (4109344, "shortest"): None,
    (4109857, "fastest"): ("battery_depleted", 847.145),
    (4109857, "congestion"): ("battery_depleted", 847.145),
    (4300647, "fastest"): ("battery_depleted", 152.773),
    (4301217, "shortest"): ("deadlock", 70.079),
    (500064, "congestion"): None,
    (500198, "fastest"): ("battery_depleted", 267.82),
    (4310551, "congestion"): None,
    (4312795, "shortest"): ("battery_depleted", 504.669),
    (4315085, "fastest"): ("battery_depleted", 1513.529),
    (4316274, "shortest"): ("battery_depleted", 829.078),
    (4320963, "congestion"): ("battery_depleted", 2154.355),
    (4317874, "shortest"): None,
    (4317874, "fastest"): None,
    (4317874, "congestion"): None,
    (4410006, "shortest"): ("deadlock", 509.876),
    (4410659, "fastest"): ("battery_depleted", 444.753),
    (4410659, "shortest"): ("battery_depleted", 430.454),
    (4411303, "shortest"): ("battery_depleted", 1056.476),
    (4411325, "congestion"): ("battery_depleted", 604.371),
    (4411943, "congestion"): ("battery_depleted", 75.958),
    (4412497, "fastest"): None,
}
"""How each hole run ends since the energy and failure rules (design §5.7): None for the 14 that reach their end, where
the check of the open waits at the end applies, else the kind and the instant of the ``RunFailure`` (19 empty batteries,
3 unresolved deadlocks), up to which the monitor checks them."""


def assert_hole_run(seed, router):
    """The hole run ends as :data:`HOLE_OUTCOMES` pins, with no violation; one that reaches its end is quiescent."""
    record = run_world(world_spec(seed), controller="reservation", router=router)
    failure = None if record.failure is None else (record.failure[0], round(record.failure[1], 3))
    assert failure == HOLE_OUTCOMES[seed, router] and record.quiescent is (failure is None)
    assert not record.violations


@pytest.mark.parametrize(("seed", "router"), GATE_WAIVER)
def test_a_run_with_a_gate_waiver_ends_with_every_open_wait_reported(seed, router):
    """A run that fails (design §5.7) is checked up to the failure; the check of the open waits at the end applies to
    a run that ends on its own (:data:`HOLE_OUTCOMES`)."""
    assert_hole_run(seed, router)


@pytest.mark.parametrize(("seed", "router"), [*BEHIND_A_REPORTED_WAIT, *FOUND_SINCE])
def test_a_run_with_a_wait_behind_a_reported_wait_ends_with_every_open_wait_reported(seed, router):
    """As above: a run that fails is checked up to the failure."""
    assert_hole_run(seed, router)


ENDED_EARLIER = {
    (7702388, "shortest"),
    (8103231, "shortest"),
    (7701490, "fastest"),
    (4300647, "fastest"),
    (4301217, "shortest"),
    (500198, "fastest"),
    (4312795, "shortest"),
    (4411943, "congestion"),
}
"""Hole runs in which the eager stuck rule below no longer shows its fault: they now end with a ``RunFailure`` before
it, or run differently since travels no longer divert to charge (design §5.7)."""


@pytest.mark.parametrize(
    ("seed", "router"),
    [run for run in (*GATE_WAIVER, *BEHIND_A_REPORTED_WAIT, *FOUND_SINCE) if run not in ENDED_EARLIER],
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
    assert record.failure is not None and (record.failure[0], round(record.failure[1], 3)) == failure
    assert not record.violations
    assert record.fingerprint.digest == digest
    assert features <= exercised(spec, record.events) <= present(spec) | NOT_IN_A_SPEC


@pytest.mark.parametrize(
    ("seed", "router", "victim", "at"),
    [(100021, "shortest", "agv-b", 465.021), (100029, "shortest", "agv-g", 859.984)],
)
def test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move(seed, router, victim, at):
    """At one instant the first round of a deadlock stages a step aside of `victim`, and the set left is unresolved:
    the run fails there (design §5.7). The staged step aside never runs, and ``run.failed`` is the last event."""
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
    """The run fails at the instant of the first unloaded travel to a parking node, after the travel is routed (a
    process started with it fails at the same instant)."""
    idle_travel = FleetCoordinator._idle_travel

    def cut(env):
        yield env.timeout(0)
        fail(env, "stalled", "cut at a trip to park", Diagnosis(time=float(env.now)))

    def cutting(self, agv, target, purpose="travel"):
        if any(area.node == target for area in self.parking_areas):
            self.env.process(cut(self.env))
        return (yield from idle_travel(self, agv, target, purpose))

    monkeypatch.setattr(FleetCoordinator, "_idle_travel", cutting)


@pytest.mark.parametrize(
    ("seed", "controller", "at", "node", "agv"),
    [(619, "free", 86.385, "g0_0", "agv-e"), (88, "reservation", 137.397, "c03", "agv-e")],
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
