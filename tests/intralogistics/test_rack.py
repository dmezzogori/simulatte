"""The rack: slots by span, side and level along an aisle, the slots of one vertical served from one aisle node under
one exclusive service, with a lift and a descent that depend on the level's height (design §5.2, W31; companion K-01
to K-05 and AC-21)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics import control
from simulatte.intralogistics.agv import AGV, AGVState, LiftSpeeds
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import InvalidDecision
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    AgvStateChanged,
    MissionConcluded,
    MissionStateChanged,
    PalletMoved,
    PositionReleased,
    ServiceEnded,
    TrafficReleased,
    TrafficWaitEnded,
    TrafficWaitStarted,
    ServicePhase,
    ServiceStarted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Phase, Position, PositionState, Service, create_pallet
from simulatte.intralogistics.rack import Rack, RackSlot
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy
from simulatte.layout import Address, Explicit, Lanes, LayoutBundle, LayoutError, LayoutNotReady
from simulatte.trace import Trace, TraceRecorder
from tests.intralogistics.pallet_support import SKU_A, PalletInvariants, builder_type, line_world
from tests.intralogistics.traffic_support import FullReplay

LEVELS = (0.0, 1.5, 3.0)
LIFT = LiftSpeeds(0.25, 0.5, 0.25, 0.5)
"""Up loaded, up unloaded, down loaded, down unloaded, in m/s."""


class RackWorld:
    """The rack ``rack-R`` on the aisle nodes `aisle` (``R`` first, then 1.25 m apart along x), a source buffer ``SRC``
    of ``A`` at ``R``, `vehicles` vehicles at ``R`` with a load time of 1.0 and an unload time of 2.0, the type's lift
    `lift`, a sink ``SNK`` at `sink` when given (``T`` is 10 m beyond ``R`` on the other side), under free flow."""

    def __init__(
        self,
        *,
        aisle: tuple[str, ...] = ("R",),
        vehicles: int = 1,
        lift: LiftSpeeds | None = LIFT,
        sink: str | None = None,
        observed: bool = True,
        trace: Path | None = None,
        **options: Any,
    ) -> None:
        env = self.env = Environment(debug=observed)
        if trace is not None:
            TraceRecorder(env, trace)
        if observed:
            self.replay = FullReplay(env)
            self.invariants = PalletInvariants(env)
        nodes = [Node(name, 1.25 * i, 0.0) for i, name in enumerate(aisle)]
        arcs = [Arc(a, b, bidirectional=True) for a, b in zip(nodes, nodes[1:])]
        if sink == "T":
            far = Node("T", -10.0, 0.0)
            arcs.append(Arc(nodes[0], far, bidirectional=True))
            nodes.append(far)
        env.layout.set_network(Explicit(LayoutGraph(nodes, arcs)))
        ref = env.layout.node
        kind = builder_type(load_time=1.0, unload_time=2.0, lift=lift)
        self.agvs = [AGV(env=env, agv_type=kind, agv_id=f"v{i}", initial_node=ref("R")) for i in range(vehicles)]
        self.source = Buffer(env=env, name="SRC", node=ref("R"), capacity=vehicles, source=[SKU_A])
        self.sink = None if sink is None else Buffer(env=env, name="SNK", node=ref(sink), capacity=1, sink=True)
        self.rack = Rack(
            env=env, name="rack-R", aisle=[ref(name) for name in aisle], levels=LEVELS, **{"heading": 0.0, **options}
        )
        self.fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=self.agvs)
        env.activate()

    def drop(self, index: int, slot: Position) -> Mission:
        """`index`'s vehicle takes the pallet of the source's position `index` into `slot`."""
        pallet = self.source.positions[index].pallet
        assert pallet is not None
        return self.fleet.assign(pallet, slot, self.agvs[index])

    def take(self, index: int, slot: Position) -> tuple[Pallet, Mission]:
        """A pallet created in `slot`, taken to the sink by `index`'s vehicle."""
        assert self.sink is not None
        pallet = create_pallet(slot, SKU_A)
        return pallet, self.fleet.assign(pallet, self.sink.positions[0], self.agvs[index])

    def of(self, *types: type[Any], **match: Any) -> list[Any]:
        return [
            e
            for e in self.replay.events
            if isinstance(e, types) and all(getattr(e, name) == value for name, value in match.items())
        ]

    def phases(self, agv: str) -> list[tuple[float, str, float]]:
        return [(float(e.t), e.phase, e.duration) for e in self.of(ServicePhase, agv=agv)]

    def services(self, agv: str) -> list[tuple[float, float]]:
        started = [float(e.t) for e in self.of(ServiceStarted, agv=agv)]
        ended = [float(e.t) for e in self.of(ServiceEnded, agv=agv)]
        return list(zip(started, ended, strict=True))

    def states(self, agv: str) -> list[tuple[float, str, str]]:
        return [(float(e.t), e.previous, e.state) for e in self.of(AgvStateChanged, agv=agv)]

    def sample(self, times: tuple[float, ...], read: Any) -> list[tuple[float, Any]]:
        """`read()` at each of `times`, from a process; filled as the run goes."""
        env, samples = self.env, []

        def look() -> Any:
            for time in times:
                yield env.timeout(time - env.now)
                samples.append((time, read()))

        env.process(look())
        return samples


# --- services --------------------------------------------------------------------------------------------------------


def test_a_drop_off_at_height_lifts_then_lowers() -> None:
    w = RackWorld()
    slot = w.rack.slot(0, 0, "left", 1)
    assert slot.id == "rack-R/1"
    mission = w.drop(0, slot)
    serving = w.sample((0.5, 1.5, 11.5, 12.5), lambda: w.env.entities.snapshot()["rack-R"]["serving"])
    w.env.run()
    moves = [(float(e.t), e.target) for e in w.of(PalletMoved, pallet=mission.pallet.id)]
    assert moves == [(1.0, "v0"), (9.0, "rack-R/1")]  # on board at 1.0, in the slot at 9.0
    assert w.phases("v0") == [(1.0, "lift", 6.0), (7.0, "base", 2.0), (9.0, "descent", 3.0)]
    assert slot.state is PositionState.OCCUPIED and mission.dropped_off_at == 9.0
    assert w.services("v0") == [(1.0, 12.0)] and mission.concluded_at == 12.0
    (started,) = w.of(ServiceStarted)
    (ended,) = w.of(ServiceEnded)
    assert started.deltas.ops == (("put", "rack-R", "serving", "rack-R/1", "v0"),)
    assert ended.deltas.ops == (("delete", "rack-R", "serving", "rack-R/1"),)
    assert serving == [(0.5, {}), (1.5, {"rack-R/1": "v0"}), (11.5, {"rack-R/1": "v0"}), (12.5, {})]
    assert w.invariants.checked > 0


def test_a_pick_up_at_height() -> None:
    w = RackWorld(sink="R")
    slot = w.rack.slot(0, 0, "left", 2)
    pallet, mission = w.take(0, slot)
    seen = w.sample((6.5, 7.5), lambda: (slot.state, w.agvs[0].pallet))
    w.env.run()
    assert w.phases("v0") == [(0.0, "lift", 6.0), (6.0, "base", 1.0), (7.0, "descent", 12.0)]
    assert [(float(e.t), e.source, e.target) for e in w.of(PalletMoved, pallet=pallet.id)] == [
        (7.0, "rack-R/2", "v0"),
        (21.0, "v0", "SNK/0"),
    ]
    (departed,) = w.of(PositionReleased, position="rack-R/2")
    assert (float(departed.t), departed.exit, departed.reason) == (7.0, True, "departed")
    assert seen == [(6.5, (PositionState.OCCUPIED, None)), (7.5, (PositionState.FREE, pallet))]
    states = [(float(e.t), e.state) for e in w.of(MissionStateChanged, mission=mission.id)]
    assert (19.0, "loaded_travel") in states and states[-1] == (21.0, "concluded")
    assert mission.picked_up_at == 7.0 and mission.concluded_at == 21.0
    assert w.services("v0") == [(0.0, 19.0)]


def test_level_zero_has_no_vertical_phase() -> None:
    w = RackWorld()
    slot = w.rack.slot(0, 0, "right", 0)
    mission = w.drop(0, slot)
    w.env.run()
    assert w.phases("v0") == [(1.0, "base", 2.0)]  # no lift, no descent, no timeout of length 0
    assert mission.dropped_off_at == mission.concluded_at == 3.0
    assert w.services("v0") == [(1.0, 3.0)]  # the service is exclusive, so it is reported
    pallet = slot.pallet
    assert pallet is not None
    assert w.rack.service(slot, pallet, w.agvs[0], "pick_up") == Service()
    assert w.rack.service_time(w.agvs[0].agv_type, slot, "drop_off") == 0.0


def test_a_type_without_lift() -> None:
    w = RackWorld(lift=None, vehicles=2)
    high, low = w.rack.slot(0, 0, "left", 1), w.rack.slot(0, 0, "left", 0)
    agv = w.agvs[0]
    assert w.rack.check_reachable(high, agv, "drop_off") == "no_lift" and "no_lift" in control.RULES
    assert w.rack.check_reachable(low, agv, "drop_off") is None
    before, events = w.env.entities.snapshot(), len(w.replay.events)
    with pytest.raises(InvalidDecision) as refused:
        w.drop(0, high)
    assert refused.value.rule == "no_lift"
    assert w.env.entities.snapshot() == before and len(w.replay.events) == events
    assert high.state is PositionState.FREE and w.fleet.queue(agv) == () and w.fleet.current(agv) is None
    assert w.rack.check_reachable(high, agv, "pick_up") == "no_lift"  # a pick-up from above the floor too
    mission = w.drop(1, low)
    w.env.run()
    assert mission.concluded_at == 3.0 and w.phases("v1") == [(1.0, "base", 2.0)]
    with pytest.raises(ValueError, match="'standard' cannot lift"):
        w.rack.service_time(agv.agv_type, high, "pick_up")


def test_one_vehicle_per_vertical() -> None:
    w = RackWorld(vehicles=2)
    low, high = w.rack.slot(0, 0, "left", 0), w.rack.slot(0, 0, "right", 2)
    assert w.rack.service_lock(low) is w.rack.service_lock(high)
    first, second = w.drop(0, low), w.drop(1, high)
    w.env.run()
    assert w.services("v0") == [(1.0, 3.0)]
    assert w.states("v1") == [
        (0.0, "IDLE", "SERVICE"),
        (1.0, "SERVICE", "OPERATIONAL_WAIT"),
        (3.0, "OPERATIONAL_WAIT", "SERVICE"),
        (23.0, "SERVICE", "IDLE"),
    ]
    assert w.phases("v1") == [(3.0, "lift", 12.0), (15.0, "base", 2.0), (17.0, "descent", 6.0)]
    assert (first.concluded_at, second.concluded_at) == (3.0, 23.0)

    # two verticals are served at once
    w = RackWorld(aisle=("R", "R1"), vehicles=2)
    near, far = w.rack.slot(0, 0, "left", 1), w.rack.slot(1, 0, "left", 1)
    assert w.rack.service_lock(near) is not w.rack.service_lock(far)
    w.drop(0, near), w.drop(1, far)
    w.env.run()
    ((a_start, a_end),), ((b_start, b_end),) = w.services("v0"), w.services("v1")
    assert (a_start, a_end) == (1.0, 12.0) and a_start < b_start < a_end < b_end
    assert all(state != "OPERATIONAL_WAIT" for _, _, state in w.states("v1"))


def test_ac21_one_service_per_vertical() -> None:
    """Companion AC-21: slots of one vertical at levels 0 and 1; an A drop-off into level 0 and a B pick-up from level 1
    at that node at once. One service at a time, the vertical times of the pick-up in K-04's sequence (lift unloaded,
    base, descent loaded); the slot is free at the end of the base pick-up, and the vertical when B leaves the node."""
    w = RackWorld(vehicles=2, sides=("left",), sink="T")
    assert [w.rack.address(slot).level for slot in w.rack.positions[:2]] == [0, 1]
    a_slot, b_slot = w.rack.positions[0], w.rack.positions[1]
    a = w.drop(0, a_slot)
    pallet, b = w.take(1, b_slot)
    seen = w.sample((5.0,), lambda: (b_slot.state, w.rack.serving))
    w.env.run()
    assert w.phases("v1") == [(0.0, "lift", 3.0), (3.0, "base", 1.0), (4.0, "descent", 6.0)]
    assert w.phases("v0") == [(10.0, "base", 2.0)]
    assert w.services("v1") == [(0.0, 10.0)] and w.services("v0") == [(10.0, 12.0)]  # one at a time
    assert (1.0, "SERVICE", "OPERATIONAL_WAIT") in w.states("v0")
    (taken,) = [e for e in w.of(PalletMoved, pallet=pallet.id) if e.source == "rack-R/1"]
    assert float(taken.t) == 4.0 == b.picked_up_at
    assert seen == [(5.0, (PositionState.FREE, {"rack-R/1": "v1"}))]  # the slot is free, the vertical still served
    leaves = [e for e in w.of(AgvMoveStarted, agv="v1") if e.from_node == "R"]
    assert float(leaves[0].t) == 10.0  # B leaves the node as A's service starts
    assert a.concluded_at == 12.0 and a_slot.pallet is not None and b.concluded_at is not None


def test_ac21_under_reservation_control_the_node_is_held_until_the_vehicle_leaves() -> None:
    """AC-21 with the node reserved (K-03: the node stays occupied until the vehicle leaves). On the builder's line, the
    rack ``rack-N2`` has its one vertical at ``N2``; B (1 m long) stands there and picks up from level 1 for the sink
    ``WH-B``, A brings a pallet from ``WH-A`` for level 0. The slot is free at the end of B's base pick-up (4.0) and the
    service ends at 10.0, when B moves off, but B holds ``N2`` until its length has cleared the node, sqrt(2) s later
    at 1 m/s²: only then is A, waiting before ``N2`` since 6.5, granted the node, and its service starts on arrival."""
    w = line_world(
        vehicles={"A": "WH_A_OUT", "B": "N2"},
        agv_type=builder_type(load_time=1.0, unload_time=2.0, lift=LIFT, length=1.0),
        holders=lambda env, ref: {
            "rack": Rack(env=env, name="rack-N2", aisle=[ref("N2")], levels=LEVELS, sides=("left",), heading=0.0)
        },
        controller=lambda env, graph: ReservationController(env=env, graph=graph, policy=StandardTrafficPolicy()),
    )
    rack = w.holders["rack"]
    low, high = rack.positions[0], rack.positions[1]
    a_pallet = w.source.positions[0].pallet
    assert a_pallet is not None and (rack.height(low), rack.height(high)) == (0.0, 1.5)
    a = w.fleet.assign(a_pallet, low, w.agvs["A"])
    b_pallet = create_pallet(high, SKU_A)
    b = w.fleet.assign(b_pallet, w.sink.positions[0], w.agvs["B"])
    held = []

    def look() -> Any:
        for time in (4.5, 10.5, 11.0, 11.5):
            yield w.env.timeout(time - w.env.now)
            held.append((time, high.state, w.env.entities.snapshot()["N2"]["reserved_by"]))

    w.env.process(look())
    w.env.run()
    left = 10.0 + math.sqrt(2.0)
    assert [(float(e.t), e.phase, e.duration) for e in w.of(ServicePhase, agv="B")] == [
        (0.0, "lift", 3.0),
        (3.0, "base", 1.0),
        (4.0, "descent", 6.0),
    ]
    (taken,) = [e for e in w.of(PalletMoved, pallet=b_pallet.id) if e.source == "rack-N2/1"]
    assert float(taken.t) == 4.0 == b.picked_up_at
    assert [float(e.t) for e in w.of(ServiceEnded, agv="B")] == [10.0]
    assert [float(e.t) for e in w.of(AgvMoveStarted, agv="B", from_node="N2")] == [10.0]
    (waited,) = w.of(TrafficWaitStarted, agv="A")
    assert (float(waited.t), waited.node, waited.resources, waited.blockers) == (6.5, "N2", ("N1~N2", "N2"), ("B",))
    free = PositionState.FREE
    assert held == [(4.5, free, ("B",)), (10.5, free, ("B",)), (11.0, free, ("B",)), (11.5, free, ("A",))]
    (released,) = [e for e in w.of(TrafficReleased, agv="B") if "N2" in e.resources]
    (granted,) = w.of(TrafficWaitEnded, agv="A")
    assert float(released.t) == float(granted.t) == left and granted.reason == "granted"
    assert [(float(e.t), float(f.t)) for e, f in zip(w.of(ServiceStarted, agv="A"), w.of(ServiceEnded, agv="A"))] == [
        (15.995792509741516, 17.995792509741516)
    ]
    assert a.concluded_at == 17.995792509741516 and low.pallet is a_pallet and b.concluded_at == 20.0
    assert "OPERATIONAL_WAIT" not in {e.state for e in w.of(AgvStateChanged, agv="A")}  # the node orders them first


def test_the_serving_state_replays_and_does_not_depend_on_observers() -> None:
    seen = {}
    for observed in (True, False):
        w = RackWorld(vehicles=2, sink="R", observed=observed)
        w.drop(0, w.rack.slot(0, 0, "left", 1))
        w.take(1, w.rack.slot(0, 0, "right", 2))
        seen[observed] = w.sample((0.5, 6.5, 12.5, 19.5, 30.5), lambda w=w: w.rack.serving)
        w.env.run()
        if observed:  # the full replay compared every entity, serving included, after every event
            assert len(w.of(ServiceStarted)) == 2 and w.env.entities.snapshot()["rack-R"]["serving"] == {}
    assert seen[True] == seen[False]
    assert seen[True] == [
        (0.5, {"rack-R/5": "v1"}),
        (6.5, {"rack-R/5": "v1"}),
        (12.5, {"rack-R/5": "v1"}),
        (19.5, {"rack-R/1": "v0"}),
        (30.5, {}),
    ]


# --- addresses, times and arguments ------------------------------------------------------------------------------


def test_slot_addresses() -> None:
    w = RackWorld(aisle=("R", "R1", "R2", "R3"), places_per_span=2, observed=False)
    rack = w.rack
    assert (rack.verticals, rack.spans, rack.levels, rack.sides, rack.capacity) == (4, 2, LEVELS, ("left", "right"), 24)
    ids = []
    for span in range(2):
        for place in range(2):
            for side_index, side in enumerate(("left", "right")):
                for level in range(3):
                    position = rack.slot(span, place, side, level)
                    vertical = span * 2 + place
                    assert position.id == f"rack-R/{((vertical * 2) + side_index) * 3 + level}"
                    assert rack.address(position) == RackSlot(span, place, side, level)
                    assert rack.vertical(position) == vertical and rack.height(position) == LEVELS[level]
                    assert (
                        position.node is rack.aisle_node(vertical)
                        and position.node.id == ("R", "R1", "R2", "R3")[vertical]
                    )
                    ids.append(position.id)
    assert sorted(ids, key=lambda text: int(text.split("/")[1])) == [f"rack-R/{i}" for i in range(24)]
    assert [position.id for position in rack.positions] == [f"rack-R/{i}" for i in range(24)]
    assert rack.free_positions() == rack.positions
    create_pallet(rack.positions[3], SKU_A)
    assert rack.free_positions() == rack.positions[:3] + rack.positions[4:]
    assert rack.service_nodes() == frozenset(rack.aisle) and [node.id for node in rack.aisle] == ["R", "R1", "R2", "R3"]
    assert "rack-R" in repr(rack)
    for bad in ((2, 0, "left", 0), (0, 2, "left", 0), (0, 0, "up", 0), (0, 0, "left", 3), (0, 0, "left", True)):
        with pytest.raises(ValueError, match="rack-R"):
            rack.slot(*bad)  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="not one of its slots"):
        rack.address(w.source.positions[0])
    with pytest.raises(ValueError, match="vertical"):
        rack.aisle_node(4)
    prepared = Environment()  # a rack is built before activation: here after the layout is prepared
    prepared.layout.set_network(Explicit(LayoutGraph([Node("R", 0.0, 0.0)], [])))
    prepared.layout.prepare()
    one_side = Rack(env=prepared, name="rack-Q", aisle=[prepared.layout.node("R")], levels=(0.0,), sides=("right",))
    assert one_side.aisle_node(0).id == "R"  # made after preparation: bound at once
    with pytest.raises(ValueError, match="side"):
        one_side.slot(0, 0, "left", 0)


def test_service_times_and_phases() -> None:
    w = RackWorld(vehicles=1, observed=False)
    rack, agv = w.rack, w.agvs[0]
    kind = agv.agv_type
    first, second = rack.slot(0, 0, "left", 1), rack.slot(0, 0, "right", 2)
    assert rack.service_time(kind, first, "drop_off") == 1.5 / 0.25 + 1.5 / 0.5 == 9.0
    assert rack.service_time(kind, first, "pick_up") == 1.5 / 0.5 + 1.5 / 0.25 == 9.0
    assert rack.service_time(kind, second, "drop_off", load_weight=5.0) == 3.0 / 0.25 + 3.0 / 0.5 == 18.0
    assert rack.service_time(kind, second, "pick_up") == 18.0
    pallet = create_pallet(second, SKU_A)
    assert rack.service(second, pallet, agv, "drop_off") == Service(
        before=Phase("lift", 12.0), after=Phase("descent", 6.0)
    )
    assert rack.service(second, pallet, agv, "pick_up") == Service(
        before=Phase("lift", 6.0), after=Phase("descent", 12.0)
    )
    unlifted = RackWorld(lift=None, observed=False)
    slot = unlifted.rack.slot(0, 0, "left", 2)
    with pytest.raises(ValueError, match="'standard'"):
        unlifted.rack.service_time(unlifted.agvs[0].agv_type, slot, "drop_off")
    with pytest.raises(ValueError, match="'standard'"):
        unlifted.rack.service(slot, pallet, unlifted.agvs[0], "drop_off")
    assert unlifted.rack.service_time(unlifted.agvs[0].agv_type, unlifted.rack.slot(0, 0, "left", 0), "pick_up") == 0.0


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"aisle": ()}, "at least one node"),
        ({"aisle": ("R", "R")}, "distinct"),
        ({"aisle": ("R", "R1", "R2"), "places_per_span": 2}, "multiple of places_per_span"),
        ({"places_per_span": 0}, "places_per_span"),
        ({"places_per_span": True}, "places_per_span"),
        ({"levels": ()}, "at least one height"),
        ({"levels": (-1.0, 2.0)}, "at least 0"),
        ({"levels": (0.0, math.nan)}, "finite"),
        ({"levels": (0.0, math.inf)}, "finite"),
        ({"levels": (0.0, True)}, "finite"),
        ({"levels": (0.0, 2.0, 2.0)}, "strictly increasing"),
        ({"levels": (0.0, 2.0, 1.0)}, "strictly increasing"),
        ({"sides": ()}, "sides"),
        ({"sides": ("right", "left")}, "sides"),
        ({"sides": ("left", "left")}, "sides"),
        ({"sides": ("up",)}, "sides"),
        ({"bay_width": 0.0}, "bay_width"),
        ({"depth": math.inf}, "depth"),
        ({"aisle_width": -3.0}, "aisle_width"),
        ({"heading": math.nan}, "heading"),
    ],
)
def test_invalid_arguments_raise(changes: dict[str, Any], message: str) -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node(n, float(i), 0.0) for i, n in enumerate(("R", "R1", "R2"))], [])))
    options: dict[str, Any] = {"aisle": ("R",), "levels": LEVELS, **changes}
    options["aisle"] = [env.layout.node(name) for name in options["aisle"]]
    with pytest.raises(ValueError, match=message):
        Rack(env=env, name="rack-R", **options)
    assert env.entities.live() == ()


def test_the_aisle_is_pending_until_the_layout_is_prepared_and_read_only() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("R", 0.0, 0.0)], [])))
    rack = Rack(env=env, name="rack-R", aisle=[env.layout.node("R")], levels=LEVELS, heading=0.0)
    with pytest.raises(LayoutNotReady):
        _ = rack.aisle
    with pytest.raises(LayoutNotReady):
        _ = rack.positions[0].node
    env.layout.prepare()
    assert rack.aisle_node(0).id == "R"
    with pytest.raises(LayoutError):
        rack.aisle = (Node("R", 0.0, 0.0),)  # ty: ignore[invalid-assignment]
    with pytest.raises(LayoutError):
        Rack(env=env, name="rack-X", aisle=[Node("R", 0.0, 0.0)], levels=LEVELS)  # ty: ignore[invalid-argument-type]


def test_a_rack_records_its_drawing_geometry(tmp_path: Path) -> None:
    path = tmp_path / "rack.simtrace"
    w = RackWorld(trace=path, bay_width=1.25, depth=1.0, aisle_width=3.0)
    w.drop(0, w.rack.slot(0, 0, "left", 1))
    with w.env:
        w.env.run()
    expected = {
        "capacity": 6,
        "levels": (0.0, 1.5, 3.0),
        "sides": ("left", "right"),
        "verticals": 1,
        "places_per_span": 1,
        "bay_width": 1.25,
        "depth": 1.0,
        "aisle_width": 3.0,
    }
    live = w.env.entities.snapshot()["rack-R"]
    assert live["$kind"] == "rack" and {key: live[key] for key in expected} == expected
    assert type(live["bay_width"]) is float and type(live["capacity"]) is int
    initial = Trace.open(path).state_at((0.0, -1))["rack-R"]
    assert {key: initial[key] for key in expected} == expected
    assert {key: dict(initial[key]) for key in ("pallets", "skus", "reserved", "exits", "serving")} == dict.fromkeys(
        ("pallets", "skus", "reserved", "exits", "serving"), {}
    )
    for event in w.replay.events:  # constants: no delta writes them
        assert all(op[2] not in expected for op in event.deltas.ops if op[1] == "rack-R")


# --- layout ----------------------------------------------------------------------------------------------------------


def aisle_layout(aisle: dict[str, tuple[float, float]], **options: Any) -> tuple[Environment, Rack]:
    """A rack ``rack-R`` along the aisle nodes `aisle` (joined in order), `bay_width` 1.25, `depth` 1.0 and
    `aisle_width` 3.0 unless `options` change them."""
    env = Environment()
    nodes = [Node(name, x, y) for name, (x, y) in aisle.items()]
    env.layout.set_network(
        Explicit(LayoutGraph(nodes, [Arc(a, b, bidirectional=True) for a, b in zip(nodes, nodes[1:])]))
    )
    rack = Rack(
        env=env,
        name="rack-R",
        aisle=[env.layout.node(name) for name in aisle],
        levels=LEVELS,
        **{"bay_width": 1.25, "depth": 1.0, "aisle_width": 3.0, **options},
    )
    return env, rack


FOUR = {"R": (0.0, 0.0), "R1": (1.25, 0.0), "R2": (2.5, 0.0), "R3": (3.75, 0.0)}


def corners(bundle: LayoutBundle) -> list[tuple[float, float]]:
    return [(corner[0], corner[1]) for corner in bundle["targets"]["rack-R"]["outline"]]


def test_the_outline_of_a_rack_of_four_verticals() -> None:
    env, _ = aisle_layout(FOUR)
    bundle = env.layout.prepare().bundle
    assert bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == "layered-v3"
    assert bundle["targets"]["rack-R"]["node_ids"] == ("R", "R1", "R2", "R3")
    assert corners(bundle) == [(-0.625, -2.5), (4.375, -2.5), (4.375, 2.5), (-0.625, 2.5)]
    placement = bundle["resolved"]["placements"]["rack-R"]
    assert tuple(placement["position"]) == (1.875, 0.0, 0.0) and placement["rotation"] == 0.0
    assert dict(placement["footprint"]) == {"width": 5.0, "depth": 5.0, "height": 0.0}
    bundle.check()
    assert LayoutBundle.from_dict(bundle.to_dict()).full_hash == bundle.full_hash


def test_a_rack_with_one_side_spans_that_side_only() -> None:
    env, _ = aisle_layout(FOUR, sides=("left",))
    assert {y for _, y in corners(env.layout.prepare().bundle)} == {-1.5, 2.5}
    env, _ = aisle_layout(FOUR, sides=("right",))
    assert {y for _, y in corners(env.layout.prepare().bundle)} == {-2.5, 1.5}


def test_the_heading_runs_from_the_first_aisle_node_to_the_last() -> None:
    env, _ = aisle_layout({"R": (0.0, 0.0), "R1": (0.0, -1.25)})  # southwards: 270 degrees
    assert corners(env.layout.prepare().bundle) == [(-2.5, 0.625), (-2.5, -1.875), (2.5, -1.875), (2.5, 0.625)]
    env, _ = aisle_layout({"R": (0.0, 0.0), "R1": (1.0, 1.0)})  # diagonal
    placement = env.layout.prepare().bundle["resolved"]["placements"]["rack-R"]
    assert placement["rotation"] == pytest.approx(45.0)
    env, _ = aisle_layout({"R": (0.0, 0.0), "R1": (-1.25, 0.0)})  # westwards
    assert env.layout.prepare().bundle["resolved"]["placements"]["rack-R"]["rotation"] == 180.0
    env, _ = aisle_layout({"R": (0.0, 0.0), "R1": (0.0, 1.25)})  # northwards
    assert env.layout.prepare().bundle["resolved"]["placements"]["rack-R"]["rotation"] == 90.0


def test_a_rack_of_one_vertical_needs_a_heading() -> None:
    env, _ = aisle_layout({"R": (0.0, 0.0)})
    with pytest.raises(LayoutError, match="rack-R.*one vertical.*heading"):
        env.layout.prepare()
    env, _ = aisle_layout({"R": (0.0, 0.0)}, heading=90.0)
    bundle = env.layout.prepare().bundle
    assert corners(bundle) == [(2.5, -0.625), (2.5, 0.625), (-2.5, 0.625), (-2.5, -0.625)]
    placement = bundle["resolved"]["placements"]["rack-R"]
    assert tuple(placement["position"]) == (0.0, 0.0, 0.0) and placement["rotation"] == 90.0
    assert dict(placement["footprint"]) == {"width": 1.25, "depth": 5.0, "height": 0.0}


def test_a_tiny_negative_heading_gives_the_outline_of_heading_0() -> None:
    heading = math.degrees(math.atan2(-1.1e-16, 1.0))  # % 360 rounds to 360.0
    tiny = aisle_layout({"R": (0.0, 0.0)}, heading=heading)[0].layout.prepare().bundle
    zero = aisle_layout({"R": (0.0, 0.0)}, heading=0.0)[0].layout.prepare().bundle
    assert corners(tiny) == corners(zero)
    assert tiny["resolved"]["placements"]["rack-R"]["rotation"] == 0.0


def test_two_aisle_handles_of_one_node_are_refused() -> None:
    """Two lanes that meet: the last vertex of ``L`` and the first of ``M`` are distinct handles of one intersection
    node. A rack on both would have two verticals, two locks and one node: preparation refuses it, and so does a rack
    made once the layout is prepared."""

    def lanes() -> tuple[Environment, list[Any]]:
        env = Environment()
        vertex = lambda name, x, y: {"id": name, "position": [x, y, 0]}  # noqa: E731
        env.layout.set_network(
            Lanes(
                {
                    "L": {"vertices": [vertex("a", 0, 0), vertex("b", 10, 0)]},
                    "M": {"vertices": [vertex("a", 10, 0), vertex("b", 10, 10)]},
                }
            )
        )
        refs = [
            env.layout.node_at(Address({"kind": "lane_vertex", "lane": lane, "vertex": name}))
            for lane, name in (("L", "b"), ("M", "a"))
        ]
        assert refs[0] != refs[1]
        return env, refs

    env, refs = lanes()
    Rack(env=env, name="rack-R", aisle=refs, levels=LEVELS, heading=0.0)
    with pytest.raises(LayoutError, match="'rack-R'.*resolve to one node"):
        env.layout.prepare()
    env, refs = lanes()
    env.layout.prepare()
    with pytest.raises(LayoutError, match="'rack-R'.*resolve to one node"):
        Rack(env=env, name="rack-R", aisle=refs, levels=LEVELS, heading=0.0)
    assert all(entity.kind != "rack" for entity in env.entities.live())


def test_a_rack_whose_ends_coincide_needs_a_heading() -> None:
    env, _ = aisle_layout({"R": (0.0, 0.0), "R1": (1.0, 0.0), "R2": (0.0, 0.0)})
    with pytest.raises(LayoutError, match="first and last aisle nodes"):
        env.layout.prepare()


def test_the_vehicle_states_of_a_lifted_service_count_as_service() -> None:
    w = RackWorld()
    w.drop(0, w.rack.slot(0, 0, "left", 2))
    w.env.run()
    agv = w.agvs[0]
    assert w.of(MissionConcluded) and agv.state is AGVState.IDLE
    assert agv.state_durations[AGVState.SERVICE] == math.fsum(agv.state_durations.values()) == 1.0 + 12.0 + 2.0 + 6.0


def test_a_rack_is_built_before_activation() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("R", 0.0, 0.0)], [])))
    node = env.layout.node("R")
    env.activate()
    with pytest.raises(RuntimeError, match="Rack: a rack is built before activation"):
        Rack(env=env, name="late", aisle=[node], levels=LEVELS)
