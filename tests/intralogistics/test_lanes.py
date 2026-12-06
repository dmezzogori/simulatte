"""Lane evidence (plan 2, Task 27; design §5.6, §9, D1, D2): the claim that carries a row's lane zone, why the zone
covers the access nodes (D1), the junction as a service node (D2), the cases of §9 under ``WaitOnly`` and
``StandardTrafficPolicy``, and that no corridor is derived through a row (ruling R1).

What the code does (``TrafficNetwork._ahead``, ``ReservationController``): a held-back zone is added to the claim of
leg ``k`` of a route exactly when leg ``k + 1`` exists in the same route and enters the zone (its segment or its end
node is a member) and no leg ``0..k`` lies in the zone; the reservation controller grants a claim all or nothing; free
flow enforces nothing. So the zone is in the claim of the leg onto the node just before the zone's first member, only
when the legs into the row belong to one travel (Task 26 composes them into one), and a travel that starts on that node
claims the zone with its first leg instead (D2).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvRouted,
    AgvMoveStarted,
    MissionConcluded,
    TrafficDeadlock,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.network import TrafficNetwork, Zone
from simulatte.intralogistics.pallet import PositionState, create_pallet
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from simulatte.layout import Explicit
from tests.intralogistics.lane_support import LANE_TYPE, Aisles, LaneWorld, lane_graph, lane_world, lane_zones
from tests.intralogistics.lane_worlds import (
    LaneMonitor,
    LaneRef,
    bounded,
    lane_world_spec,
    reference_of,
    run_lane_world,
    support_lanes,
)
from tests.intralogistics.pallet_support import SKU_A

POLICIES = ("wait_only", "standard")
SCENARIO_STEPS = 100_000
"""The bound of SimPy steps of every scenario run of this module: each takes under 1,000, so a run that reaches it
neither became quiescent nor failed, and `StepLimit` fails its test."""


def policy_of(name: str) -> Any:
    return WaitOnly() if name == "wait_only" else StandardTrafficPolicy()


# --- Step 1: the claim, on a row of buffers -----------------------------------------------------------------------
#
#   W(0,5) - K(1,5) - V(2,5)        the row A, P0, P1, B joins the bottom road at the junction J and the top road at K;
#     |        |        |           X-W and Y-V close the loop, so no node is a dead end. A buffer stands on P0 and on
#     |        B(1,4)   |           P1 (the positions), a sink on X and one on Y. Every arc is two-way, 1 m except
#     |        P1(1,3)  |           X-W and Y-V (5 m).
#     |        P0(1,2)  |
#     |        A(1,1)   |
#   X(0,0) - J(1,0) - Y(2,0)

ROW_POINTS = (
    ("X", 0, 0),
    ("J", 1, 0),
    ("Y", 2, 0),
    ("A", 1, 1),
    ("P0", 1, 2),
    ("P1", 1, 3),
    ("B", 1, 4),
    ("W", 0, 5),
    ("K", 1, 5),
    ("V", 2, 5),
)
ROW_LINKS = (
    ("X", "J"),
    ("J", "Y"),
    ("J", "A"),
    ("A", "P0"),
    ("P0", "P1"),
    ("P1", "B"),
    ("B", "K"),
    ("W", "K"),
    ("K", "V"),
    ("X", "W"),
    ("Y", "V"),
)


def row_graph() -> tuple[dict[str, Node], LayoutGraph]:
    nodes = {name: Node(name, x, y) for name, x, y in ROW_POINTS}
    return nodes, LayoutGraph(nodes.values(), [Arc(nodes[a], nodes[b]) for a, b in ROW_LINKS])


def row_zone(kind: str) -> list[Any]:
    """The members of the zone ``row``: the lane zone of D1 (the positions and both access nodes) for ``"lane"``, the
    positions only (the companion's G-34 before W37) for ``"positions"``."""
    chain = ["A", "P0", "P1", "B"] if kind == "lane" else ["P0", "P1"]
    return [*chain, *zip(chain, chain[1:])]


def claim_ids(network: TrafficNetwork, nodes: dict[str, Node], route: str, leg: int) -> list[str]:
    claim = network.claim([nodes[name] for name in route.split()], leg)
    return [item.resource.id for item in claim.items]  # type: ignore[union-attr]


def row_network(kind: str) -> tuple[dict[str, Node], TrafficNetwork]:
    nodes, graph = row_graph()
    members = tuple(nodes[m] if isinstance(m, str) else (nodes[m[0]], nodes[m[1]]) for m in row_zone(kind))
    return nodes, TrafficNetwork(graph, zones=[Zone("row", members, capacity=1, hold_back=True)])


def test_the_claim_onto_the_junction_includes_the_lane_zone() -> None:
    """With the zone over A, P0, P1 and B, the claims of legs X->J and J->A of the route X, J, A, P0, P1 contain it; the
    claim of the route X, J alone does not (no next leg enters the zone)."""
    nodes, network = row_network("lane")
    route = "X J A P0 P1"
    assert "row" in claim_ids(network, nodes, route, 0)
    assert "row" in claim_ids(network, nodes, route, 1)
    assert "row" not in claim_ids(network, nodes, "X J", 0)
    assert "row" not in claim_ids(network, nodes, "X J Y", 0)


def test_a_zone_over_the_positions_only_is_claimed_one_leg_later() -> None:
    """With the zone over P0 and P1 only, the claim of leg X->J does not contain it and the claim of leg J->A does: a
    vehicle waiting for the row would wait on J, the junction."""
    nodes, network = row_network("positions")
    route = "X J A P0 P1"
    assert "row" not in claim_ids(network, nodes, route, 0)
    assert "row" in claim_ids(network, nodes, route, 1)


@dataclass
class RowRun:
    env: Environment
    controller: Any
    monitor: LaneMonitor
    waits: list[tuple[float, str, str, str]] = field(default_factory=list)
    """``(time, vehicle, node it stands on, node it means to enter)`` of each ``traffic.wait_started``."""
    concluded: list[tuple[float, str]] = field(default_factory=list)
    routes: list[tuple[float, str, tuple[str, ...], str]] = field(default_factory=list)
    """``(time, vehicle, nodes, reason)`` of each ``agv.routed``."""
    failure: RunFailure | None = None


def run_row(
    kind: str,
    policy: str,
    *,
    home: str = "X",
    near_full: bool = False,
    sink: str = "Y",
    controller: str = "reservation",
) -> RowRun:
    """The row of buffers under a ``ReservationController`` with `policy` (or free flow for `controller` ``"free"``):
    ``first`` starts on Y and takes the pallet of the buffer on P1 (picked up in 10 s) to the sink on `sink` (Y, or K
    beyond the row's far end); ``second`` starts on X and, at 5, when ``first`` is in the row, takes the pallet of the
    buffer on `home` (X, or the junction J) to the empty buffer on P0. With `near_full` the buffer on P0 holds a pallet
    and ``second`` is given nothing. The `LaneMonitor` watches the row A, P0, P1, B with its junctions J and K and the
    zone ``row``. The run is bounded by `SCENARIO_STEPS` SimPy steps (`StepLimit` fails the test)."""
    env = Environment(debug=True)
    _, graph = row_graph()
    env.layout.set_network(
        Explicit(graph, zones={"row": {"members": row_zone(kind), "capacity": 1, "hold_back": True}})
    )
    ref = env.layout.node
    far = Buffer(env=env, name="far", node=ref("P1"), capacity=1, initial={SKU_A: 1}, pick_time=10.0)
    near = Buffer(env=env, name="near", node=ref("P0"), capacity=1, initial={SKU_A: 1} if near_full else None)
    drain = Buffer(env=env, name="drain", node=ref(sink), capacity=1, sink=True)
    home_buffer = Buffer(env=env, name="home", node=ref(home), capacity=1, initial={SKU_A: 1})
    traffic = (
        ReservationController(env=env, graph=env.layout.graph(), policy=policy_of(policy))
        if controller == "reservation"
        else None
    )
    first = AGV(env=env, agv_type=LANE_TYPE, agv_id="first", initial_node=ref("Y"))
    second = AGV(env=env, agv_type=LANE_TYPE, agv_id="second", initial_node=ref("X"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[first, second], traffic_controller=traffic)
    Coordinator(env=env, fleets=[fleet], controller=Controller())
    _, reference_graph = row_graph()
    lane = LaneRef("near", 0, "row", ("A", "P0", "P1", "B"), ("J", "K"), ("near/0", "far/0"))
    zones = {"row": {"members": row_zone(kind), "capacity": 1, "hold_back": True}}
    monitor = LaneMonitor(
        env,
        fleet.traffic_controller,
        [fleet],
        {"first": first, "second": second},
        reference=reference_of(reference_graph, zones, derive_corridors=True),
        lanes=[lane],
        extents={"first": 0.0, "second": 0.0},
        plain={"first", "second"},
    )
    run = RowRun(env, fleet.traffic_controller, monitor)

    def on(event: Any) -> None:
        if isinstance(event, TrafficWaitStarted):
            agv = env.entities.get(event.agv)
            assert isinstance(agv, AGV) and agv.current_node is not None
            run.waits.append((float(event.t), event.agv, agv.current_node.id, event.node))
        elif isinstance(event, MissionConcluded):
            run.concluded.append((float(event.t), event.agv))
        elif isinstance(event, AgvRouted):
            run.routes.append((float(event.t), event.agv, event.nodes, event.reason))

    env.bus.subscribe(on, (TrafficWaitStarted, MissionConcluded, AgvRouted))
    env.activate()
    bounded(env, SCENARIO_STEPS)
    fleet.assign(far.positions[0].pallet, drain.positions[0], first)  # type: ignore[arg-type]

    def later() -> Any:
        yield env.timeout(5)
        fleet.assign(home_buffer.positions[0].pallet, near.positions[0], second)  # type: ignore[arg-type]

    if not near_full:
        env.process(later())
    try:
        env.run()
    except RunFailure as error:
        run.failure = error
    return run


def test_a_zone_over_the_positions_only_deadlocks_a_wait_for_the_row() -> None:
    """Zone over P0 and P1 only, ``WaitOnly``: ``second``, loaded on X, is granted X->J and waits on J for the row,
    where ``first`` picks up at P1; ``first``, leaving the row by J, waits for J: ``RunFailure("deadlock")`` at 15
    naming both, ``second`` holding J (the monitor reports the wait on the junction). The same scenario with A and B in
    the zone completes under either policy: ``second`` waits on X (its claim onto J holds the zone back) and the
    junction stays free for ``first``. Under the standard policy the positions-only deadlock is resolved, but by
    ``first`` stepping aside into the row's far end, after which the two vehicles meet on the row's nodes: only the
    zone of D1 keeps a row to one vehicle."""
    run = run_row("positions", "wait_only")
    assert run.failure is not None and run.failure.kind == "deadlock"
    assert run.failure.diagnosis.vehicles == ("first", "second") and float(run.env.now) == 15.0
    junction = run.env.layout.prepare().network.node(run.env.layout.node("J").address)
    assert [agv.id for agv in run.controller.ledger.holders(junction)] == ["second"]
    assert run.waits == [(7.0, "second", "J", "A"), (15.0, "first", "P1", "P0")]
    assert run.monitor.violations == [(7.0, "LANE waited for a row on its access node or junction", "second", "J")]

    resolved = run_row("positions", "standard")
    assert resolved.failure is None and resolved.concluded == [(18.0, "second"), (59.0, "first")]
    assert (15.0, "first", ("P1", "B"), "step_aside") in resolved.routes
    assert any(violation[1] == "LANE two vehicles on a row's nodes" for violation in resolved.monitor.violations)

    for policy in POLICIES:
        lane = run_row("lane", policy)
        assert lane.failure is None, policy
        assert lane.waits == [(6.0, "second", "X", "J")]
        assert lane.concluded == [(20.0, "first"), (22.0, "second")]
        assert not lane.monitor.violations


def test_a_travel_that_starts_on_the_junction_waits_on_it() -> None:
    """D2: ``second`` picks its pallet up on the junction J (a buffer there), so its travel into the row starts on J:
    its first leg J->A carries the zone, it waits on J, the row's way out, and under ``WaitOnly`` ``first`` cannot
    leave: ``RunFailure("deadlock")``. That is why a junction is a service node, where no vehicle rests or waits to
    enter: a travel from the node before it would have waited there instead (the previous test)."""
    nodes, network = row_network("lane")
    assert "row" in claim_ids(network, nodes, "J A P0", 0)
    run = run_row("lane", "wait_only", home="J")
    assert run.waits == [(7.0, "second", "J", "A"), (17.0, "first", "A", "J")]
    assert run.failure is not None and run.failure.kind == "deadlock"
    assert run.failure.diagnosis.vehicles == ("first", "second") and float(run.env.now) == 17.0
    assert run.monitor.violations == [(7.0, "LANE waited for a row on its access node or junction", "second", "J")]


# --- Step 2: the cases of §9, on the lane world -------------------------------------------------------------------


@dataclass(frozen=True)
class Record:
    """What Step 3 compares: every arrival ``(vehicle, node, time)`` in order, every wait ``(vehicle, node it stands
    on, node it means to enter, since, until)``, every conclusion ``(vehicle, time)``, and the outcome (the failure's
    kind, time and vehicles, or None)."""

    arrivals: tuple[tuple[str, str, float], ...]
    waits: tuple[tuple[str, str, str, float, float | None], ...]
    concluded: tuple[tuple[str, float], ...]
    outcome: tuple[str, float, tuple[str, ...]] | None


@dataclass
class Case:
    aisles: Aisles
    fleets: dict[str, tuple[str, ...]]
    setup: Callable[[LaneWorld], list[tuple[float, Callable[[LaneWorld], None]]]]
    """Builds what the case needs before activation and returns its timed actions."""


@dataclass
class CaseRun:
    world: LaneWorld
    record: Record
    monitor: LaneMonitor
    deadlocks: list[tuple[tuple[str, ...], str]]


def run_case(
    case: Case,
    policy: str,
    *,
    derive_corridors: bool = True,
    without: tuple[str, ...] = (),
) -> CaseRun:
    """Run `case` on a lane world of 3 rows of 4 columns under ``ReservationController`` with `policy`, without the
    fleets named in `without`, with the `LaneMonitor` watching; the actions of a removed fleet's vehicles are
    skipped."""
    env = Environment(debug=True)
    fleets = {name: nodes for name, nodes in case.fleets.items() if name not in without}
    w = lane_world(env, aisles=case.aisles, policy=policy_of(policy), derive_corridors=derive_corridors, fleets=fleets)
    monitor = LaneMonitor(
        env,
        w.traffic,
        list(w.fleets.values()),
        w.vehicles,
        reference=reference_of(
            lane_graph(3, 4, case.aisles),
            lane_zones(3, 4, "lane"),
            derive_corridors=derive_corridors,
            rows=support_lanes(3, 4),
        ),
        lanes=support_lanes(3, 4),
        extents=dict.fromkeys(w.vehicles, 0.0),
        plain=set(w.vehicles),
    )
    arrivals: list[tuple[str, str, float]] = []
    waits: dict[tuple[str, float], list[Any]] = {}
    concluded: list[tuple[str, float]] = []
    deadlocks: list[tuple[tuple[str, ...], str]] = []
    moving: dict[str, str] = {}

    def on(event: Any) -> None:
        t = float(event.t)
        if isinstance(event, AgvMoveStarted):
            moving[event.agv] = event.to_node
        elif isinstance(event, AgvMoveEnded) and moving.pop(event.agv, None) == event.node:
            arrivals.append((event.agv, event.node, t))
        elif isinstance(event, TrafficWaitStarted):
            agv = w.vehicles[event.agv]
            assert agv.current_node is not None
            waits[event.agv, t] = [event.agv, agv.current_node.id, event.node, t, None]
        elif isinstance(event, TrafficWaitEnded):
            open_wait = next(wait for wait in reversed(waits.values()) if wait[0] == event.agv)
            open_wait[4] = t
        elif isinstance(event, MissionConcluded):
            concluded.append((event.agv, t))
        elif isinstance(event, TrafficDeadlock):
            deadlocks.append((event.agvs, event.action))

    env.bus.subscribe(on, "*")
    actions = case.setup(w)
    env.activate()
    bounded(env, SCENARIO_STEPS)
    for at, action in actions:

        def act(at: float = at, action: Callable[[LaneWorld], None] = action) -> Any:
            yield env.timeout(at)
            action(w)

        env.process(act())
    outcome = None
    try:
        env.run()
    except RunFailure as error:
        outcome = (error.kind, float(env.now), error.diagnosis.vehicles)
    record = Record(
        tuple(arrivals),
        tuple(tuple(wait) for wait in waits.values()),
        tuple(concluded),
        outcome,  # type: ignore[misc]
    )
    return CaseRun(w, record, monitor, deadlocks)


def has(w: LaneWorld, *vehicles: str) -> bool:
    return all(vehicle in w.vehicles for vehicle in vehicles)


def assign(
    source: str, position: tuple[int, int] | None, vehicle: str, *, index: int = 0, sink: str = "sink"
) -> Callable[[LaneWorld], None]:
    """An action: the vehicle takes the pallet at `index` of the buffer `source` (``"source"``, a buffer's name, or
    ``"P r c"`` for the pallet on that position) to `position` of the area, or for None to the first free position of
    the buffer `sink`."""

    def act(w: LaneWorld) -> None:
        if not has(w, vehicle):
            return
        if source.startswith("P "):
            _, row, column = source.split()
            pallet = w.area.position(int(row), int(column)).pallet
        else:
            holder = w.env.entities.get(source)
            assert isinstance(holder, Buffer)
            pallet = holder.positions[index].pallet
        assert pallet is not None
        if position is None:
            drain = w.env.entities.get(sink)
            assert isinstance(drain, Buffer)
            destination = next(p for p in drain.positions if p.state is PositionState.FREE)
        else:
            destination = w.area.position(*position)
        agv = w.vehicles[vehicle]
        fleet = agv.fleet
        assert isinstance(fleet, Fleet)
        fleet.assign(pallet, destination, agv)

    return act


def leave(vehicle: str, target: str) -> Callable[[LaneWorld], None]:
    """An action: the vehicle, if it still stands in a row, is sent to `target` (a rest move)."""

    def act(w: LaneWorld) -> None:
        if not has(w, vehicle):
            return
        agv = w.vehicles[vehicle]
        fleet = agv.fleet
        assert isinstance(fleet, Fleet)
        if agv.current_node in fleet.executor.lane_nodes and not fleet.busy(agv):
            fleet.send(agv, w.node(target), "rest")

    return act


def _one_vehicle_per_lane(w: LaneWorld) -> list[tuple[float, Callable[[LaneWorld], None]]]:
    create_pallet(w.area.position(0, 3), SKU_A)
    return [(0.0, assign("source", (0, 0), "B-0")), (0.0, assign("P 0 3", None, "C-0"))]


def _way_out(w: LaneWorld) -> list[tuple[float, Callable[[LaneWorld], None]]]:
    return [
        (0.0, assign("source", (1, 1), "B-0")),
        (12.0, assign("source", (1, 0), "B-1", index=1)),
        (40.0, leave("B-0", "ST")),
    ]


def _two_rows(w: LaneWorld) -> list[tuple[float, Callable[[LaneWorld], None]]]:
    Buffer(env=w.env, name="east", node=w.ref("EB"), capacity=1, initial={SKU_A: 1})
    return [(0.0, assign("source", (0, 1), "B-0")), (0.0, assign("east", (2, 1), "B-1"))]


def _both_sides(w: LaneWorld) -> list[tuple[float, Callable[[LaneWorld], None]]]:
    create_pallet(w.area.position(1, 3), SKU_A)
    create_pallet(w.area.position(2, 3), SKU_A)
    Buffer(env=w.env, name="west", node=w.ref("SRB"), capacity=1, initial={SKU_A: 1}, pick_time=3.0)
    Buffer(env=w.env, name="north", node=w.ref("ET"), capacity=1, sink=True)
    return [
        (0.0, assign("source", (0, 1), "B-0")),
        (0.0, assign("P 1 3", None, "C-0")),
        (0.0, assign("west", (2, 0), "B-1")),
        (5.0, assign("P 2 3", None, "C-1", sink="north")),
        (30.0, leave("B-1", "ST")),
    ]


def _crossing(w: LaneWorld) -> list[tuple[float, Callable[[LaneWorld], None]]]:
    if has(w, "W-0"):
        create_pallet(w.area.position(1, 3), SKU_A)

    def through(w: LaneWorld) -> None:
        agv = w.vehicles["T-0"]
        fleet = agv.fleet
        assert isinstance(fleet, Fleet)
        fleet.send(agv, w.node("SRT"), "rest")

    return [
        (0.0, assign("source", (1, 0), "B-0")),
        (2.0, assign("P 1 3", None, "W-0")),
        (3.0, through),
        (20.0, leave("B-0", "ST")),
    ]


def _two_way(w: LaneWorld) -> list[tuple[float, Callable[[LaneWorld], None]]]:
    def through(w: LaneWorld) -> None:
        agv = w.vehicles["T-0"]
        fleet = agv.fleet
        assert isinstance(fleet, Fleet)
        fleet.send(agv, w.node("SB"), "rest")

    return [
        (0.0, assign("source", (1, 1), "B-0")),
        (12.0, assign("source", (1, 0), "W-0", index=1)),
        (26.0, through),
        (27.0, leave("B-0", "ET")),
    ]


CASES = {
    "one_vehicle_per_lane": Case("loop", {"B": ("SRC",), "C": ("SNK",)}, _one_vehicle_per_lane),
    "way_out": Case("loop", {"B": ("SRC", "SRB")}, _way_out),
    "two_rows": Case("loop", {"B": ("SRC", "ERB")}, _two_rows),
    "both_sides": Case("loop", {"B": ("SRC", "SRB"), "C": ("SNK", "ERB")}, _both_sides),
    "crossing": Case("crossing", {"B": ("SRC",), "W": ("ERT",), "T": ("ERB",)}, _crossing),
    "two_way": Case("two_way", {"B": ("SRC",), "W": ("EB",), "T": ("ST",)}, _two_way),
}


def arrivals_of(record: Record, vehicle: str) -> list[tuple[str, float]]:
    return [(node, t) for agv, node, t in record.arrivals if agv == vehicle]


def waits_of(record: Record, vehicle: str) -> list[tuple[Any, ...]]:
    return [tuple(wait[1:]) for wait in record.waits if wait[0] == vehicle]


def at(record: Record, vehicle: str, node: str, after: float = -1.0) -> float:
    """The first arrival of `vehicle` on `node` later than `after`."""
    return next(t for agv, n, t in record.arrivals if agv == vehicle and n == node and t > after)


def clean(run: CaseRun) -> None:
    assert run.monitor.violations == []


@pytest.mark.parametrize("policy", POLICIES)
def test_one_vehicle_per_lane(policy: str) -> None:
    """A drop-off at P(0,0) from the start side and a pick-up at P(0,3) from the end side, both confirmed at 0: C-0
    claims row 0 first (its leg onto EJ0, at 2), B-0 waits on SB, the node before SJ0, from 3 to 8, and enters after
    C-0 has left by EJ0; the monitor finds at most one vehicle on row 0's nodes after every event. Both policies give
    this run."""
    run = run_case(CASES["one_vehicle_per_lane"], policy)
    record = run.record
    clean(run)
    assert record.outcome is None
    assert record.waits == (("B-0", "SB", "SJ0", 3.0, 8.0),)
    assert run.monitor.lane_waits == 1  # C-0 holds the zone B-0 waits for
    assert at(record, "C-0", "EA0") == 5.0 and at(record, "C-0", "EJ0", after=5.0) == 9.0
    assert at(record, "B-0", "SA0") == 11.0
    assert record.concluded == (("B-0", 13.0), ("C-0", 30.0))


@pytest.mark.parametrize("policy", POLICIES)
def test_the_way_out_is_held(policy: str) -> None:
    """``aisles="loop"``: B-0 drops off at P(1,1) and stays in row 1 with no mission; B-1, given a drop-off at P(1,0) at
    12, arrives for the occupied row and waits on SJ0, the node before the junction SJ1, never on SJ1 or SA1. The
    vehicle inside leaves by SJ1 with no ``traffic.wait_started`` (the junction is free) and the waiter enters after it.
    Under ``WaitOnly`` B-0 leaves when the test sends it, at 40; under the standard policy B-1's wait has it make way
    at once, at 21."""
    run = run_case(CASES["way_out"], policy)
    record = run.record
    clean(run)
    assert record.outcome is None
    leaves = 40.0 if policy == "wait_only" else 21.0
    assert record.waits == (("B-1", "SJ0", "SJ1", 21.0, leaves + 3.0),)
    assert [(n, t) for n, t in arrivals_of(record, "B-0") if t > leaves][:3] == [
        ("P1_0", leaves + 1.0),
        ("SA1", leaves + 2.0),
        ("SJ1", leaves + 3.0),
    ]
    assert at(record, "B-1", "SA1") > at(record, "B-0", "SJ1", after=leaves)
    assert record.concluded == (("B-0", 11.0), ("B-1", leaves + 8.0))


@pytest.mark.parametrize("policy", POLICIES)
def test_two_vehicles_enter_one_area_in_different_rows(policy: str) -> None:
    """B-0 drops off at P(0,1) and B-1 at P(2,1), both confirmed at 0: B-0 is in row 0 from 6 and stays there; B-1
    passes row 0's junction SJ0 at 12 and is in row 2 from 17: two rows of one area held at once, no wait at all."""
    run = run_case(CASES["two_rows"], policy)
    record = run.record
    clean(run)
    assert record.outcome is None and record.waits == ()
    assert at(record, "B-0", "SA0") == 6.0 and at(record, "B-1", "SJ0") == 12.0 and at(record, "B-1", "SA2") == 17.0
    assert record.concluded == (("B-0", 9.0), ("B-1", 20.0))
    assert "two rows of one area held at once" in run.monitor.features


@pytest.mark.parametrize("policy", POLICIES)
def test_a_drop_off_side_and_a_pick_up_side_at_once(policy: str) -> None:
    """Rows 0 and 1 at once from opposite sides: B-0 enters row 0 by SA0 at 6, C-0 row 1 by EA1 at 7. Row 2: B-1 (from
    a buffer on SRB) holds it first and drops off at P(2,0); C-1, given the pallet on P(2,3) at 5, waits on EJ1, the
    node before its junction EJ2, from 11 until B-1 has left by the start side, and enters after it. B-1 leaves when
    the test sends it (30) under ``WaitOnly``, by a make-way move (15) under the standard policy.

    A cost of the geometry, not of the rule: EJ1, where C-1 waits for row 2, is row 1's junction, so C-0, leaving row 1
    with its pallet, waits on EA1 for EJ1 as long as C-1 waits there. The zone keeps the waited-for row's way out free,
    not the way out of the row whose junction is the node before it."""
    run = run_case(CASES["both_sides"], policy)
    record = run.record
    clean(run)
    assert record.outcome is None
    assert at(record, "B-0", "SA0") == 6.0 and at(record, "C-0", "EA1") == 7.0 and at(record, "B-0", "P0_1") == 8.0
    leaves = 30.0 if policy == "wait_only" else 15.0
    assert [(n, t) for n, t in arrivals_of(record, "B-1") if t > leaves][:2] == [
        ("SA2", leaves + 1.0),
        ("SJ2", leaves + 2.0),
    ]
    assert ("EJ1", "EJ2", 11.0, leaves + 1.0) in waits_of(record, "C-1")
    assert at(record, "C-1", "EA2") > leaves + 2.0
    assert ("EA1", "EJ1", 10.0, leaves + 1.0) in waits_of(record, "C-0")


THROUGH = [("EB", 5.0), ("EJ0", 7.0), ("EJ1", 9.0), ("EJ2", 11.0), ("ET", 13.0), ("ST", 20.0), ("SRT", 22.0)]
"""T-0's arrivals in the crossing case, with or without the row's two vehicles."""


@pytest.mark.parametrize("policy", POLICIES)
def test_through_traffic_passes_a_junction_while_a_vehicle_waits_for_its_row(policy: str) -> None:
    """``aisles="crossing"``: B-0 drops off at P(1,0) (in row 1 from 8, its mission concluded at 10); W-0, given the
    pallet on P(1,3) at 2, comes down the end return aisle from ERT and waits on the feeder EF1 from 7; T-0, sent at 3
    from ERB up the end aisle to SRT, passes the junction EJ1 at 9 while W-0 waits there. T-0's arrival times equal
    those of the same world without B-0 and W-0. W-0 enters once B-0 has left: sent out at 20 under ``WaitOnly``, by a
    make-way move at 11 under the standard policy."""
    run = run_case(CASES["crossing"], policy)
    alone = run_case(CASES["crossing"], policy, without=("B", "W"))
    clean(run)
    clean(alone)
    assert arrivals_of(run.record, "T-0") == arrivals_of(alone.record, "T-0") == THROUGH
    ends = 21.0 if policy == "wait_only" else 11.0
    assert waits_of(run.record, "W-0")[0] == ("EF1", "EJ1", 7.0, ends)
    assert run.record.concluded[0] == ("B-0", 10.0) and run.record.outcome is None


@pytest.mark.parametrize("policy", POLICIES)
def test_through_traffic_toward_a_waiter_on_a_two_way_aisle_closes_a_cycle(policy: str) -> None:
    """``aisles="two_way"``: B-0 is in row 1 (dropped off at P(1,1)); W-0 arrives for row 1 and waits on SJ0 from 26;
    T-0, sent at 26 from ST down the aisle, takes the junction SJ1 and arrives there at 30; B-0, sent out at 27, reaches
    SA1 at 29 and waits for SJ1. T-0 then waits on SJ1 for SJ0, held by W-0, which waits for the row, held by B-0,
    which waits for SJ1: a cycle. Under ``WaitOnly``: ``RunFailure("deadlock")`` at 30 with the three. Under the
    standard policy the deadlock is resolved by T-0's reroute round the end aisle and every mission concludes. A
    two-way aisle lets through traffic stop on a row's junction facing the waiter: the limit Task 32 reports for
    plan 3."""
    run = run_case(CASES["two_way"], policy)
    record = run.record
    clean(run)
    # W-0 waits for the row B-0 holds; B-0's own wait needs the zone it holds, T-0's none: one wait for a row
    assert run.monitor.lane_waits == 1
    open_ = policy == "wait_only"
    assert record.waits[:3] == (
        ("W-0", "SJ0", "SJ1", 26.0, None if open_ else 32.0),
        ("B-0", "SA1", "SJ1", 29.0, None if open_ else 30.0),
        ("T-0", "SJ1", "SJ0", 30.0, None if open_ else 30.0),
    )
    if open_:
        assert record.outcome == ("deadlock", 30.0, ("B-0", "T-0", "W-0"))
        assert run.deadlocks == [(("B-0", "T-0", "W-0"), "unresolved")]
    else:
        assert record.outcome is None and run.deadlocks == [(("B-0", "T-0", "W-0"), "reroute")]
        assert record.concluded == (("B-0", 11.0), ("W-0", 37.0))


# --- Step 3: no corridor through a row (ruling R1) -------------------------------------------------------------------

ROW_NODES = frozenset(node for lane in support_lanes(3, 4) for node in lane.nodes)
"""The nodes of the rows of the 3 by 4 lane world (access nodes and positions)."""


def corridors(network: TrafficNetwork) -> dict[str, frozenset[str]]:
    return {c.id: frozenset(n.id for n in c.nodes) for c in network.corridors}


@pytest.mark.parametrize("aisles", ["loop", "two_way", "crossing"])
def test_no_corridor_is_derived_through_a_row(aisles: Aisles) -> None:
    """R1 (Davide, 2026-12-05): the reservation controller derives no corridor with a node of a staging row among its
    nodes. Without the rule each row would be a corridor from junction to junction (``corridor:EA0`` over EJ0, EA0,
    P0_3 ... P0_0, SA0, SJ0, and so for rows 1 and 2), in every aisle style; with it those three are absent and the
    corridors over no row are derived as before: in two-way aisles the road SJ2, ST, ET, EJ2 (``corridor:ET``), in the
    other styles none (their aisles are one-way)."""
    env = Environment(debug=True)
    w = lane_world(env, aisles=aisles)
    env.activate()
    assert isinstance(w.traffic, ReservationController)
    network = w.traffic.network
    graph = network.graph
    every = corridors(
        TrafficNetwork(graph, capacities={n: network.capacity(n) for n in graph.nodes}, zones=network.zones)
    )
    through_rows = {cid for cid, nodes in every.items() if nodes & ROW_NODES}
    assert through_rows == {"corridor:EA0", "corridor:EA1", "corridor:EA2"}
    assert every["corridor:EA1"] == {"EJ1", "EA1", "P1_3", "P1_2", "P1_1", "P1_0", "SA1", "SJ1"}
    assert corridors(network) == {cid: nodes for cid, nodes in every.items() if cid not in through_rows}
    assert corridors(network) == ({"corridor:ET": frozenset({"SJ2", "ST", "ET", "EJ2"})} if aisles == "two_way" else {})


def test_no_corridor_leaves_out_the_nodes_it_names() -> None:
    """``ReservationController(no_corridor=)`` (W72; the plant passes the nodes of its aisle zones): no corridor is
    derived with a node of those ids among its nodes, beside the rows' (R1). In two-way aisles the only corridor is
    ``corridor:ET`` (SJ2, ST, ET, EJ2): naming ST or its port EJ2 leaves it out, naming a node of no corridor (SRC)
    changes nothing, and with ``derive_corridors`` false the keyword has nothing to leave out. An id that is not a node
    of the graph raises ``ValueError`` at activation, with ``derive_corridors`` true or false, and a single string
    (which would be read as its characters) raises ``TypeError`` at construction."""
    road = {"corridor:ET": frozenset({"SJ2", "ST", "ET", "EJ2"})}
    for no_corridor, expected in (((), road), (("ST",), {}), (("EJ2",), {}), (("SRC",), road)):
        env = Environment(debug=True)
        w = lane_world(env, aisles="two_way", no_corridor=no_corridor)
        env.activate()
        assert isinstance(w.traffic, ReservationController)
        assert corridors(w.traffic.network) == expected, no_corridor
    env = Environment(debug=True)
    w = lane_world(env, aisles="two_way", derive_corridors=False, no_corridor=("ST",))
    env.activate()
    assert isinstance(w.traffic, ReservationController) and corridors(w.traffic.network) == {}
    for derive in (True, False):
        env = Environment(debug=True)
        lane_world(env, aisles="two_way", derive_corridors=derive, no_corridor=("ST", "nowhere"))
        with pytest.raises(ValueError, match="no_corridor: 'nowhere' not a node of the graph"):
            env.activate()
    with pytest.raises(TypeError, match="no_corridor: give an iterable of node ids, not the string 'ST'"):
        lane_world(Environment(debug=True), aisles="two_way", no_corridor="ST")


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("name", sorted(CASES))
def test_the_cases_of_step_2_with_no_corridor_through_a_row(name: str, policy: str) -> None:
    """The cases of §9 (Step 2), whose pinned records above are those they had with corridors derived over the rows
    (before R1, they were equal with and without those corridors: with D1's zone the corridor's claim from its port and
    the zone's held-back claim fall on the same leg, onto the junction). No corridor of the network has a row node, and
    every record equals the record with no corridor derived at all, except in ``two_way`` under the standard policy,
    where the difference comes from a corridor over no row: in two-way aisles ST and ET have two neighbours, so the
    road SJ2, ST, ET, EJ2 is a corridor. At 26 T-0 holds it towards SJ2, so the make-way search for B-0 refuses ST and
    ET ("a corridor held the other way is no free rest"; SB and EB are roots of dead ends, the rest service nodes) and
    finds no node: B-0 leaves row 1 at 27, when the test sends it, instead of making way at 26 as it does with no
    corridor."""
    case = CASES[name]
    run = run_case(case, policy)
    none = run_case(case, policy, derive_corridors=False)
    for each in (run, none):
        clean(each)
    assert isinstance(run.world.traffic, ReservationController)
    assert not any(nodes & ROW_NODES for nodes in corridors(run.world.traffic.network).values())
    if (name, policy) != ("two_way", "standard"):
        assert run.record == none.record
        return
    assert corridors(run.world.traffic.network) == {"corridor:ET": frozenset({"SJ2", "ST", "ET", "EJ2"})}
    assert [(n, t) for n, t in arrivals_of(run.record, "B-0") if t > 11.0][:1] == [("P1_0", 28.0)]
    assert [(n, t) for n, t in arrivals_of(none.record, "B-0") if t > 11.0][:1] == [("P1_0", 27.0)]


STUB_CHAIN = ("QS", "XS", "JS", "SA", "P0_0", "P0_1", "P0_2", "EA", "JE", "XE", "QE")
STUB_ROW = ("SA", "P0_0", "P0_1", "P0_2", "EA")


def stub_world(
    policy: Any,
    *,
    spur: bool = False,
    capacities: dict[str, int] | None = None,
    controller_first: bool = False,
) -> LaneWorld:
    """One row of three positions whose junctions JS and JE have two neighbours each: the chain QS, XS, JS, SA, P0_0 to
    P0_2, EA, JE, XE, QE joins the two ports QS and QE (capacity 2), and two loops close the world above (QS, a, c, QE)
    and below (QS, b, e, f, d, QE); the source hangs below QS, the sink below QE. With `spur`, P0_1 is joined to ``a``
    by Y1 and Y2, so P0_1 is a port. Fleet B: B-0 on the source, B-1 on ``b``. With `controller_first` the reservation
    controller is built before the staging area."""
    xs = {name: float(x) for x, name in enumerate(STUB_CHAIN)}
    points = {
        **{name: (x, 0.0) for name, x in xs.items()},
        **{"SRC": (0.0, -1.0), "SNK": (10.0, -1.0), "a": (0.0, 1.0), "c": (10.0, 1.0)},
        **{"b": (-1.0, 0.0), "d": (11.0, 0.0), "e": (-1.0, 2.0), "f": (11.0, 2.0)},
    }
    pairs = [
        *zip(STUB_CHAIN, STUB_CHAIN[1:]),
        *[("SRC", "QS"), ("SNK", "QE"), ("QS", "a"), ("a", "c"), ("c", "QE")],
        *[("QS", "b"), ("b", "e"), ("e", "f"), ("f", "d"), ("d", "QE")],
    ]
    if spur:
        points.update(Y1=(5.0, 1.0), Y2=(3.0, 1.0))
        pairs += [("P0_1", "Y1"), ("Y1", "Y2"), ("Y2", "a")]
    nodes = {name: Node(name, x, y) for name, (x, y) in points.items()}
    graph = LayoutGraph(nodes.values(), [Arc(nodes[u], nodes[v]) for u, v in pairs])
    env = Environment(debug=True)
    lane = {"members": [*STUB_ROW, *zip(STUB_ROW, STUB_ROW[1:])], "capacity": 1, "hold_back": True}
    env.layout.set_network(Explicit(graph, capacities={"QS": 2, "QE": 2, **(capacities or {})}, zones={"lane:0": lane}))
    ref = env.layout.node

    def controller() -> ReservationController:
        return ReservationController(env=env, graph=env.layout.graph(), policy=policy)

    traffic = controller() if controller_first else None
    area = StagingArea(
        env=env,
        name="AREA",
        rows=[[ref("P0_0"), ref("P0_1"), ref("P0_2")]],
        access=[(ref("SA"), ref("EA"))],
        pitch=(1.0, 1.0),
        margin=(0.25, 0.25),
        heading=0.0,
    )
    source = Buffer(env=env, name="source", node=ref("SRC"), capacity=3, source=[SKU_A])
    sink = Buffer(env=env, name="sink", node=ref("SNK"), capacity=3, sink=True)
    traffic = traffic or controller()
    vehicles = {
        name: AGV(env=env, agv_type=LANE_TYPE, agv_id=name, initial_node=ref(node))
        for name, node in (("B-0", "SRC"), ("B-1", "b"))
    }
    fleet = Fleet(
        env=env, graph=env.layout.graph(), vehicles=list(vehicles.values()), traffic_controller=traffic, name="B"
    )
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller())
    return LaneWorld(env, area, source, sink, {"B": fleet}, vehicles, coordinator, traffic)


def without_the_rule(traffic: ReservationController) -> dict[str, frozenset[str]]:
    """The corridors that the controller's network would have with no node left out."""
    network = traffic.network
    graph = network.graph
    return corridors(
        TrafficNetwork(graph, capacities={n: network.capacity(n) for n in graph.nodes}, zones=network.zones)
    )


@pytest.mark.parametrize("policy", POLICIES)
def test_a_chain_through_a_row_is_dropped_whole(policy: str) -> None:
    """A known limit of R1 (controller ruling R11): when a row's junctions have two neighbours, the corridor through the
    row runs on to the ports QS and QE, and it is dropped whole, so the stretches QS, XS, JS and JE, XE, QE outside the
    row get neither a corridor nor a zone. B-0 drops off at P(0,2) and is sent out to ``a`` at 12; B-1, sent to P(0,1)
    at 10.5, meets it head-on on that stretch: under ``WaitOnly`` the run fails ``deadlock`` at 16 with B-0 on JS and
    B-1 waiting on XS; the standard policy resolves it and both pallets arrive. (With the corridor derived, before R1,
    the run under ``WaitOnly`` completed.) A refinement of the rule shows as a change here."""
    w = stub_world(policy_of(policy))
    env = w.env
    env.activate()
    assert isinstance(w.traffic, ReservationController)
    assert corridors(w.traffic.network).keys() == {"corridor:a", "corridor:b"}
    assert set(without_the_rule(w.traffic)["corridor:EA"]) == set(STUB_CHAIN)
    bounded(env, SCENARIO_STEPS)
    failure = None
    try:
        for t, act in ((0.0, assign("source", (0, 2), "B-0")), (10.5, assign("source", (0, 1), "B-1", index=1))):
            env.run(until=t) if t > env.now else None
            act(w)
        env.run(until=12.0)
        leave("B-0", "a")(w)
        env.run(until=120.0)
    except RunFailure as error:
        failure = (error.kind, float(env.now))
    where = {name: (agv.current_node.id, agv.state.name) for name, agv in w.vehicles.items()}
    occupied = [position.id for position in w.area.positions if position.pallet is not None]
    if policy == "wait_only":
        assert failure == ("deadlock", 16.0)
        assert where == {"B-0": ("JS", "UNLOADED_TRAVEL"), "B-1": ("XS", "TRAFFIC_WAIT")}
        assert occupied == ["AREA/2"]
    else:
        assert failure is None
        assert where == {"B-0": ("a", "IDLE"), "B-1": ("P0_1", "IDLE")}
        assert occupied == ["AREA/1", "AREA/2"]


@pytest.mark.parametrize(
    ("spur", "capacities", "port_corridor", "nodes"),
    [
        (True, None, "corridor:Y1", {"P0_1", "Y1", "Y2", "a"}),
        (False, {"SA": 2}, "corridor:JS", {"QS", "XS", "JS", "SA"}),
    ],
    ids=["a position joined outside the rows", "an access node of capacity 2"],
)
def test_a_corridor_that_touches_a_row_at_a_port_is_not_derived(
    spur: bool, capacities: dict[str, int] | None, port_corridor: str, nodes: set[str]
) -> None:
    """R1 counts the ports: a corridor whose only row node is its port (P0_1 joined to ``a`` by a spur, or the access
    node SA given capacity 2) is not derived, unlike under the test-only patch that preceded the rule, which looked at
    the interior nodes only. Every other corridor without a row node is."""
    w = stub_world(WaitOnly(), spur=spur, capacities=capacities)
    w.env.activate()
    assert isinstance(w.traffic, ReservationController)
    every = without_the_rule(w.traffic)
    assert every[port_corridor] == nodes
    assert len(nodes & set(STUB_ROW)) == 1
    assert corridors(w.traffic.network) == {cid: ns for cid, ns in every.items() if not ns & set(STUB_ROW)}
    assert port_corridor not in corridors(w.traffic.network)


@pytest.mark.parametrize("controller_first", [False, True])
def test_the_rule_does_not_depend_on_the_order_of_construction(controller_first: bool) -> None:
    """The controller reads the lanes when it builds its network at activation, so a staging area built after the
    controller is left out of corridor derivation as one built before it."""
    w = stub_world(WaitOnly(), controller_first=controller_first)
    w.env.activate()
    assert isinstance(w.traffic, ReservationController)
    assert corridors(w.traffic.network).keys() == {"corridor:a", "corridor:b"}


@pytest.mark.parametrize("seed", [9_941_020, 9_941_695])
def test_a_step_aside_does_not_stop_a_vehicle_on_a_junction(seed: int) -> None:
    """Two of the ten lane worlds of the stress (``--first 9940000``) in which, under the standard policy, a pick-up
    vehicle that waited before a junction for its row was the victim of a deadlock and stepped aside onto the junction,
    a service node that only an idle search leaves out; its resumed travel then waited on the junction for the row
    (seed 9941020: P-0 at 143.271 onto ``a1_EJ0``, its wait at 144.417). A step aside of a travel with a tail chooses
    neither junction of the row the tail enters (ruling R7'), and in these runs no wait for a row starts on a junction
    or an access node."""
    record = run_lane_world(lane_world_spec(seed), policy="standard")
    assert record.violations == ()
    assert record.outcome in ("returned", "failed")
    if record.outcome == "failed":
        assert record.failure is not None and record.failure[0] == "deadlock"
