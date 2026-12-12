"""The retry rule of the stock rest slots (W68; R3 of ``specs/research/2026-12-02-warehouse-retry-rule.md``): the rest
decision is taken once, when a vehicle ends a mission or a charge; a vehicle that must move and has no way out is kept,
and asked again only when another vehicle releases what blocks it (``WAY_FREED``) or a place is freed. No timer and no
test of progress: the slots answer no ``Wait``."""

from __future__ import annotations

from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.control import Assign, Controller, Send, Trigger, Wait
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import DecisionApplied, MissionConcluded, TrafficWaitStuck
from simulatte.intralogistics.policies import NearestIdle, NearestParking, StayInPlace
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from simulatte.intralogistics.view import View

from tests.intralogistics.lane_support import lane_world
from tests.intralogistics.pallet_support import FleetWorld, builder_type
from tests.intralogistics.test_missions import GiveUpOnce
from tests.intralogistics.test_stock_slots import Spy, coordinated, reserving, routed, source_pallets, stepped
from tests.intralogistics.traffic_support import FullReplay


def searched(monkeypatch: pytest.MonkeyPatch) -> list[tuple[float, str]]:
    """Record every ``View.standard_target`` asked: ``(now, vehicle)``."""
    asked: list[tuple[float, str]] = []
    search = View.standard_target

    def recording(self: View, agv: Any, **options: Any) -> Any:
        asked.append((self.now, agv.id))
        return search(self, agv, **options)

    monkeypatch.setattr(View, "standard_target", recording)
    return asked


# --- the case of the report's section 3 -------------------------------------------------------------------------------


@pytest.mark.parametrize("policy", [WaitOnly, StandardTrafficPolicy])
def test_a_vehicle_on_the_sink_is_asked_again_when_the_vehicle_on_its_way_out_leaves(policy: type) -> None:
    """Lane world of one row, ``loop`` aisles, ``StayInPlace`` and ``NearestIdle``. ``C-0`` stands on ``SNK``, the
    sink's node, and ``C-1`` on ``EB``, the only way out of ``SNK``; ``B-0`` drops a pallet in the row and rests. The
    rounds of ``B-0``'s ``VEHICLE_IDLE`` find no way out for ``C-0``, which is kept. At 30 a request asks for a pallet
    at the sink: ``C-1`` takes it and leaves ``EB``, a release that asks the slot again for ``C-0`` (``WAY_FREED``), and
    ``C-0`` moves off; ``C-1`` delivers. Before, under ``WaitOnly``, nothing asked again (the round at 30 was raised by
    ``REQUEST_OPENED``): ``C-0`` stayed on ``SNK`` to the horizon and ``C-1`` waited behind it, nothing delivered.
    Under the standard policy a make-way request moved ``C-0`` either way."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(env, rows=1, columns=2, aisles="loop", policy=policy(), fleets={"B": ("SRC",), "C": ("SNK", "EB")})
    rest = Spy(StayInPlace())
    w.coordinator.controller = Controller(dispatch=NearestIdle(), rest=rest)
    env.activate()
    w.fleets["B"].assign(w.source.positions[0].pallet, w.area.position(0, 0), w.vehicles["B-0"])

    def later() -> Any:
        yield env.timeout(30.0)
        pallet = next(p.pallet for p in w.source.positions if p.pallet is not None and p.exit_reserved_by is None)
        w.coordinator.request(pallet, w.sink)

    env.process(later())
    env.run(until=400.0)
    assert env.failure is None
    sends = [(float(e.t), tuple(e.subjects)) for e in replay.of(DecisionApplied) if e.slot == "rest"]
    assert (30.0, ("C-0", "ET")) in sends
    assert (30.0, "C-0") in rest.freed
    assert [e.agv for e in replay.of(MissionConcluded)] == ["B-0", "C-1"]
    assert w.vehicles["C-0"].current_node != w.node("SNK")
    assert not any(isinstance(answer, Wait) for _, answer, _ in rest.answers)


# --- the delayed-vehicle gap (W66's open half) ------------------------------------------------------------------------


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_a_vehicle_kept_behind_a_vehicle_in_its_retry_delay_is_asked_again_when_that_vehicle_moves_off(
    slot: type,
) -> None:
    """``vehicle-0`` stands on ``WH_B_IN``, the sink's node, and must move; its only way out is ``N3``, where
    ``vehicle-1`` stands, given a pallet of the source for the sink. ``vehicle-1``'s first claim is blocked by
    ``vehicle-2``, idle on ``N2``, and ``GiveUpOnce(retry_after=10.0)`` (a policy that gives up and answers
    ``StayIdle()`` to make-way) gives it up: ``vehicle-1`` stands out the delay on ``N3``. At 5.0 ``vehicle-2`` moves to
    ``S2``, off the way. At 10.0 ``vehicle-1`` goes on, moves off ``N3``, and that release asks the slot again for
    ``vehicle-0``, which goes to ``P``; ``vehicle-1`` delivers its pallet.

    Before, a vehicle in a retry delay did not count for the retry and the end of its delay raised only
    ``VEHICLE_READY``: ``vehicle-0`` stayed on the sink's node until a later ``VEHICLE_IDLE`` or ``PLACE_FREED`` (none
    came), and ``vehicle-1`` waited behind it for good, nothing delivered."""
    rest = Spy(slot())

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-1"])
        w.at(5.0, lambda: w.fleet.send(w.agvs["vehicle-2"], w.nodes["S2"], "rest"))

    w, c = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N3", "vehicle-2": "N2"},
        agv_type=builder_type(length=0.0),
        controller=reserving(GiveUpOnce(retry_after=10.0)),
        sides=[("P", 15.0, 5.0, "N3"), ("S2", 10.0, -5.0, "N2")],
        idle=["vehicle-0"],
        after=assign,
    )
    assert stepped(w.env)
    assert w.states("vehicle-1")[:3] == [
        (0.0, "IDLE", "UNLOADED_TRAVEL"),
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (10.0, "TRAFFIC_WAIT", "IDLE"),
    ]
    ((moved, _, origin, target),) = routed(w, "vehicle-0")
    assert (moved, origin, target) == (10.0, "WH_B_IN", "P")  # vehicle-1 releases N3 as it leaves, at once
    assert sorted({time for time, subject in rest.freed if subject == "vehicle-0"}) == [moved]
    assert [e.agv for e in w.of(MissionConcluded)] == ["vehicle-1"] and not w.of(TrafficWaitStuck)
    assert not any(isinstance(answer, Wait) for _, answer, _ in rest.answers)


# --- one decision per vehicle that may stay ---------------------------------------------------------------------------


def test_a_vehicle_that_may_stay_is_not_sent_again_at_the_end_of_its_rest_move() -> None:
    """``vehicle-0``, idle on ``N1``, is sent to the parking area ``PA`` beyond ``N3``, where ``vehicle-1`` stands idle;
    ``GiveUpOnce`` gives the move up on ``N2``, which is not a service node. The rest decision was taken at the end of
    the mission (here, at the start): ``vehicle-0`` stays on ``N2``. Before, its ``VEHICLE_IDLE`` at the end of the move
    asked again, and it was sent to ``PA`` once more and waited behind ``vehicle-1`` for good."""
    rest = Spy(NearestParking())
    w, c = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N3"},
        agv_type=builder_type(length=0.0),
        controller=reserving(GiveUpOnce()),
        sides=[("P", 20.0, 5.0, "WH_B_IN")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0"],
    )
    assert stepped(w.env)
    assert [r[:2] for r in routed(w, "vehicle-0")] == [(0.0, "rest")]
    agv = w.agvs["vehicle-0"]
    assert (agv.state, agv.current_node) == (AGVState.IDLE, w.nodes["N2"]) and not w.of(TrafficWaitStuck)
    assert [answer.agv.id for _, answer, _ in rest.answers if isinstance(answer, Send)] == ["vehicle-0"]


# --- kept, and asked again at a release of what blocks it or at a freed place -----------------------------------------


class Derived(ReservationController):
    """A reservation controller of another type: ``travel.blocked_ways`` does not read its blockers, so a vehicle kept
    under it is asked again at any release by another vehicle."""


@pytest.mark.parametrize("derived", [False, True])
def test_a_kept_vehicle_is_asked_again_at_a_release_of_what_blocks_it_or_at_a_freed_place(
    monkeypatch: pytest.MonkeyPatch, derived: bool
) -> None:
    """``vehicle-0`` must leave ``WH_B_IN``; ``vehicle-1`` idle on ``N3`` blocks its only way out, ``WaitOnly``. At 0.0
    the slot finds no node and keeps it with what blocks it. At 2.0 ``vehicle-2`` leaves ``N1`` for ``S1``: its releases
    do not concern ``vehicle-0``, which is not asked again, though ``vehicle-2``'s ``VEHICLE_IDLE`` asks the slot. A
    ``PLACE_FREED`` at 5.0 asks again for it (still no node). At 8.0 ``vehicle-1`` leaves ``N3`` for ``P``: that
    release asks again, and ``vehicle-0`` moves off. Under a controller of another type the blocking resources are not
    known, so any release by another vehicle asks again, ``vehicle-2``'s included."""
    asked = searched(monkeypatch)
    rest = Spy(StayInPlace())

    def moves(w: FleetWorld, c: Coordinator) -> None:
        w.at(2.0, lambda: w.fleet.send(w.agvs["vehicle-2"], w.nodes["S1"], "rest"))
        w.at(5.0, lambda: c.raise_trigger(Trigger.PLACE_FREED, w.sink))
        w.at(8.0, lambda: w.fleet.send(w.agvs["vehicle-1"], w.nodes["P"], "rest"))

    w, c = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N3", "vehicle-2": "N1"},
        agv_type=builder_type(length=0.0),
        controller=(lambda env, graph: Derived(env=env, graph=graph, policy=WaitOnly()))
        if derived
        else reserving(WaitOnly()),
        sides=[("P", 15.0, 5.0, "N3"), ("S1", 5.0, 5.0, "N1")],
        idle=["vehicle-0"],
        after=moves,
    )
    assert stepped(w.env)
    ((moved, _, origin, _),) = routed(w, "vehicle-0")
    assert (moved, origin) == (8.0, "WH_B_IN")
    by_slot = sorted({time for time, agv in asked if agv == "vehicle-0"})
    freed = sorted({time for time, subject in rest.freed if subject == "vehicle-0"})
    if derived:
        assert by_slot[:2] == [0.0, 2.0] and 5.0 in by_slot and moved in by_slot
        assert freed[0] == 2.0 and freed[-1] == moved
    else:
        assert by_slot == [0.0, 5.0, moved]
        assert freed == [moved]
    assert c._kept == {}
    assert not any(isinstance(answer, Wait) for _, answer, _ in rest.answers)


@pytest.mark.parametrize("work", ["assign", "send", "make_way"])
def test_a_kept_vehicle_that_takes_work_is_forgotten_and_not_asked_again(work: str) -> None:
    """``vehicle-0`` must leave ``WH_B_IN`` and is kept at 0.0 behind ``vehicle-1``, idle on ``N3`` (``WaitOnly``). At
    1.0 it takes work through the coordinator: an applied ``Assign`` (a pallet of the source to the sink), an applied
    ``Send`` to ``P``, or a make-way move to ``P``; the coordinator forgets it. Its travel waits for ``N3``; at 5.0
    ``vehicle-1`` leaves ``N3`` for ``S3``, a release that would have concerned the kept vehicle: no ``WAY_FREED`` is
    raised for it, and its travel goes on."""
    rest = Spy(StayInPlace())
    w, c = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N3"},
        agv_type=builder_type(length=0.0),
        controller=reserving(WaitOnly()),
        sides=[("P", 15.0, 5.0, "N3"), ("S3", 15.0, -5.0, "N3")],
        idle=["vehicle-0"],
    )
    v0, v1 = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    w.env.run(until=1.0)
    assert set(c._kept) == {v0}

    def take() -> None:
        if work == "assign":
            c.apply(Assign(source_pallets(w)[0], w.sink.positions[1], v0))
        elif work == "send":
            c.apply(Send(v0, w.nodes["P"], "rest"))
        else:
            assert c.make_way(v0, w.nodes["P"], concerned=())
        assert c._kept == {}

    w.at(1.0, take)
    w.at(5.0, lambda: w.fleet.send(v1, w.nodes["S3"], "rest"))
    assert stepped(w.env)
    assert rest.freed == [] and c._kept == {}
    assert routed(w, "vehicle-0")[0][:2] == (1.0, "travel" if work == "assign" else work.replace("send", "rest"))
    if work == "assign":
        assert [e.agv for e in w.of(MissionConcluded)] == ["vehicle-0"]
    else:
        assert v0.current_node == w.nodes["P"]


def test_released_raises_way_freed_only_for_a_kept_vehicle_it_concerns() -> None:
    """``Coordinator.released``, the notice a traffic controller of occupancy gives: nothing without a kept vehicle;
    ``WAY_FREED`` for a kept vehicle whose blocking resources meet the release, or kept without any, and never for the
    vehicle that released."""
    w, c = coordinated(
        Controller(rest=StayInPlace()),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N3", "vehicle-2": "N1"},
        agv_type=builder_type(length=0.0),
        controller=reserving(WaitOnly()),
        idle=["vehicle-0"],
    )
    w.env.run(until=1.0)
    v0, v1, v2 = (w.agvs[f"vehicle-{i}"] for i in range(3))
    n1, n3 = w.nodes["N1"], w.nodes["N3"]
    assert set(c._kept) == {v0} and n3 in (c._kept[v0] or ())
    raised: list[tuple[Any, Any]] = []
    c.raise_trigger = lambda trigger, subject=None: raised.append((trigger, subject))  # type: ignore[method-assign]
    c.released(v2, [n1])
    c.released(v0, [n3])
    assert raised == []
    c.released(v1, [n3])
    assert raised == [(Trigger.WAY_FREED, v0)]
    c._kept[v0] = None
    c.released(v2, [n1])
    assert raised[-1] == (Trigger.WAY_FREED, v0) and len(raised) == 2
    c._kept.clear()
    c.released(v1, [n3])
    assert len(raised) == 2
