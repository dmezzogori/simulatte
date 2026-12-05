"""Random lane worlds: staging areas whose rows are lanes, drop-off, pick-up and through traffic, run under the
reservation controller with an independent monitor of the lanes (plan 2, Task 27; design §5.6, §9).

`lane_world_spec(seed)` draws a world as plain data (`LaneWorldSpec`), in this order: 1 or 2 areas; for each area its
rows (1 to 3), then its columns (2 to 6), then its aisles (``"loop"``, ``"two_way"`` or ``"crossing"``, the styles of
`tests.intralogistics.lane_support`); the vehicles of the drop-off fleet ``D`` (1 to 4), of the pick-up fleet ``P``
(1 to 3) and of the through fleet ``T`` (0 to 2); a length for each fleet's type (0, or 0.5 to 1.0 m); a speed for
each (0.5 to 2.0 m/s). Every run has a horizon of 900 s. Four features follow, each drawn from its own generator,
``random.Random(f"lane-features/{seed}")``, so that the draws above are those of a world with no feature and a world
with every feature off is the world drawn before them: a parking area per fleet (`PARKING_SHARE`), a dispatch that
pre-empts (`PREEMPT_SHARE`), a kinematic profile with a minimum gap (`KINEMATIC_SHARE`) and vehicles longer than the
pitch (`LONG_SHARE`), in that order.

The world (`world_graph`): area ``k`` is the geometry of `lane_graph` for its rows, columns and aisles, its node ids
prefixed ``a{k}_`` and shifted along x so that the areas stand side by side, ``columns + 9`` m apart from start aisle
to start aisle; the area is ``area{k}``, its rows' zones ``a{k}_lane:{r}`` (capacity 1, hold-back, over the row's
positions and both access nodes: D1, W37). Two two-way roads join area ``k``'s ``EB`` and ``ET`` to area ``k + 1``'s
``SB`` and ``ST``. The endless source ``source`` stands on ``SRC``, 2 m below area 0's ``SB``, the sink ``sink`` on
``SNK``, 2 m below the last area's ``EB``; a two-way yard chain hangs below each, ``DY0, DY1, ...`` under ``SRC``
for the drop-off vehicles and ``PY0, ...`` under ``SNK`` for the pick-up vehicles, one node per vehicle, 1 m apart,
where they start. Through vehicle ``i`` shuttles along one aisle: of area ``i % areas``, the start aisle when ``(i //
areas)`` is even and the end aisle otherwise, between its ``B`` and ``T`` nodes, and starts on its ``B`` node.

Every area drops off from its start side and picks up from its end side. The coordinator's controller has the
dispatch slot `LaneDispatch`, which draws from the stream ``lanes/dispatch``: each idle drop-off vehicle gets the
source's first pallet with no exit reservation to a position drawn among the free positions that its
``check_reachable`` accepts and that it has a route to (both legs, as ``view.route_cost`` gives them); each idle
pick-up vehicle a pallet drawn among those of the areas whose pick-up check passes, to the sink's first free
position; each idle through vehicle a rest move to the other end of its aisle. The rest slot is plan 1's
`StayInPlace`, counted (`CountingRest`).

With the feature *parking*, the graph has the nodes ``DPARK`` (2 m to the left of ``SRC``, joined to it both ways) and
``PPARK`` (2 m to the right of ``SNK``, joined to it both ways), a `ParkingArea` ``dpark`` of one place per drop-off
vehicle on the first and ``ppark`` of one place per pick-up vehicle on the second, each the parking area of its own
fleet, and the rest slot is `NearestParking` (`CountingParkingRest`; the through fleet has no area and gets
``StayInPlace``'s rule). With *pre-emption*, `LaneDispatch` also gives a mission to a drop-off or pick-up vehicle that
is on a rest or make-way move with nothing queued (as plan 3b's ``free_vehicles`` allows), in vehicle id order with
the idle ones, from where an interrupt would stop it (``view.node(agv, pick_up=...)``). With *kinematic*, every type
has a trapezoidal profile of its fleet's top speed, 0.5 m/s² both ways, and a minimum gap of `MIN_GAP`; with *long*,
every type is `LONG_LENGTH` long, longer than the 1 m pitch.

`run_lane_world` builds and runs a world under ``ReservationController`` with ``WaitOnly`` or
``StandardTrafficPolicy`` and the `LaneMonitor`, counts what the brief asks (the rest and make-way moves that ended
where they started, the rest slot's ``Wait`` answers, the rows held by a vehicle with no mission longer than
`HELD_BOUND`) and returns a `LaneRunRecord`. A run that neither returns nor fails within `STEP_LIMIT` SimPy steps is
stopped and recorded with the outcome ``"unended"``.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from simulatte.environment import Environment
from simulatte.events import RunFailed
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Assign, Controller, Send, Trigger, Wait
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    AgvRouted,
    MissionConcluded,
    PalletMoved,
    ParkingEntered,
    TrafficDeadlock,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.pallet import Pallet, Position, PositionState
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestParking, StayInPlace
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from simulatte.intralogistics.view import View
from simulatte.layout import Explicit
from tests.intralogistics.lane_support import Aisles, Steady, lane_graph, lane_zones, position_id
from tests.intralogistics.pallet_support import SKU_A
from tests.intralogistics.random_worlds import Reference, TrafficMonitor, seg_id

AISLES: tuple[Aisles, ...] = ("loop", "two_way", "crossing")
FLEETS = ("D", "P", "T")
"""The drop-off, pick-up and through fleets."""
HORIZON = 900.0
"""The simulated seconds of every run of a random lane world."""
STEP_LIMIT = 1_000_000
"""SimPy steps after which a run that has neither returned nor failed is stopped as ``"unended"``: a 900 s run of the
first 20 worlds takes at most about 10,000 (`benchmarks/lane_safety.py` prints the most steps any run took), so a run
that reaches this bound loops without its clock reaching the horizon."""
HELD_BOUND = 60.0
"""A row held by a vehicle with no mission in progress for longer than this many seconds is counted (ruling R4). A
vehicle leaves a row of at most 6 positions in at most 16 s at the lowest speed drawn (0.5 m/s), its rest move asked
for at once; 60 s leaves room for the waits of its way out."""
STREAM = "lanes/dispatch"
"""The random stream of the dispatch slot."""
PARKING_SHARE = 0.35
"""The share of worlds that draw a parking area per fleet, with `NearestParking` as the rest slot."""
PREEMPT_SHARE = 0.35
"""The share of worlds whose dispatch gives missions to vehicles on a rest or make-way move."""
KINEMATIC_SHARE = 0.25
"""The share of worlds whose types have a trapezoidal profile and a minimum gap."""
LONG_SHARE = 0.25
"""The share of worlds whose vehicles are longer than the pitch."""
ACCELERATION = 0.5
"""The acceleration and the deceleration of the kinematic profile, in m/s²."""
MIN_GAP = 0.2
"""The minimum gap of the types of a world that draws the kinematic profile, in m."""
LONG_LENGTH = 1.6
"""The length of the types of a world that draws long vehicles, in m (the pitch of a row is 1 m)."""
FEATURES = ("parking", "pre-emption", "kinematic", "long vehicles")
"""The features a world may draw, in the order of `LaneWorldSpec.drawn`."""
Policy = Literal["wait_only", "standard"]


# --- the description ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AreaSpec:
    rows: int
    columns: int
    aisles: Aisles


@dataclass(frozen=True)
class LaneWorldSpec:
    """A random lane world as plain data (see the module docstring)."""

    seed: int
    areas: tuple[AreaSpec, ...]
    vehicles: tuple[int, int, int]
    """The vehicles of the drop-off, pick-up and through fleets."""
    lengths: tuple[float, float, float]
    """The length of each fleet's type, in fleet order."""
    speeds: tuple[float, float, float]
    """The constant speed (the top speed with `kinematic`) of each fleet's type, in fleet order."""
    horizon: float = HORIZON
    parking: bool = False
    """A parking area per fleet of drop-off and pick-up vehicles, and `NearestParking`."""
    preempt: bool = False
    """The dispatch also gives missions to vehicles on a rest or make-way move."""
    kinematic: bool = False
    """A trapezoidal profile (`ACCELERATION`) and a minimum gap (`MIN_GAP`) for every type."""
    long: bool = False
    """Every type is `LONG_LENGTH` long, whatever `lengths` says."""

    @property
    def aisles(self) -> str:
        """The aisle styles of the areas, distinct and in `AISLES` order, joined by ``+``."""
        return "+".join(style for style in AISLES if any(area.aisles == style for area in self.areas))

    @property
    def drawn(self) -> tuple[str, ...]:
        """The features this world draws, a subset of `FEATURES` in its order."""
        flags = (self.parking, self.preempt, self.kinematic, self.long)
        return tuple(name for name, flag in zip(FEATURES, flags, strict=True) if flag)


def without_features(spec: LaneWorldSpec) -> LaneWorldSpec:
    """`spec` with the four features off: the world that `lane_world_spec` drew for its seed before they existed (the
    tests that pin a seed's run use it)."""
    return replace(spec, parking=False, preempt=False, kinematic=False, long=False)


def lane_world_spec(seed: int) -> LaneWorldSpec:
    """The world of `seed`, drawn from ``random.Random(seed)`` in the order of the module docstring."""
    rnd = random.Random(seed)
    count = rnd.randint(1, 2)
    rows = [rnd.randint(1, 3) for _ in range(count)]
    columns = [rnd.randint(2, 6) for _ in range(count)]
    aisles = [rnd.choice(AISLES) for _ in range(count)]
    vehicles = (rnd.randint(1, 4), rnd.randint(1, 3), rnd.randint(0, 2))
    lengths = tuple(0.0 if rnd.random() < 0.5 else round(rnd.uniform(0.5, 1.0), 3) for _ in FLEETS)
    speeds = tuple(round(rnd.uniform(0.5, 2.0), 3) for _ in FLEETS)
    features = random.Random(f"lane-features/{seed}")
    parking, preempt, kinematic, long = (
        features.random() < share for share in (PARKING_SHARE, PREEMPT_SHARE, KINEMATIC_SHARE, LONG_SHARE)
    )
    return LaneWorldSpec(
        seed,
        tuple(AreaSpec(r, c, a) for r, c, a in zip(rows, columns, aisles, strict=True)),
        vehicles,
        (lengths[0], lengths[1], lengths[2]),
        (speeds[0], speeds[1], speeds[2]),
        parking=parking,
        preempt=preempt,
        kinematic=kinematic,
        long=long,
    )


# --- the geometry ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LaneRef:
    """A row as the monitor knows it, by ids: its area's id, its row, its zone, its nodes (start access, positions,
    end access), its two junctions and the ids of the positions on its position nodes, by column (``"<holder
    id>/<index>"``; the holder is usually the area, a buffer in the hand-built rows of the tests)."""

    area: str
    row: int
    zone: str
    nodes: tuple[str, ...]
    junctions: tuple[str, str]
    positions: tuple[str, ...]

    @property
    def segments(self) -> frozenset[str]:
        """The segments between consecutive row nodes."""
        return frozenset(seg_id(a, b) for a, b in zip(self.nodes, self.nodes[1:]))


def _offsets(spec: LaneWorldSpec) -> list[float]:
    offsets, x = [], 0.0
    for area in spec.areas:
        offsets.append(x)
        x += area.columns + 9.0
    return offsets


def world_graph(spec: LaneWorldSpec) -> LayoutGraph:
    """The graph of the world of `spec` (see the module docstring), built without the layout."""
    nodes: dict[str, Node] = {}
    arcs: list[Arc] = []
    last = len(spec.areas) - 1
    for k, (area, dx) in enumerate(zip(spec.areas, _offsets(spec), strict=True)):
        graph = lane_graph(area.rows, area.columns, area.aisles)
        for node in graph.nodes:
            if node.id not in ("SRC", "SNK"):
                nodes[f"a{k}_{node.id}"] = Node(f"a{k}_{node.id}", node.x + dx, node.y)
        for source in graph.nodes:
            for target, arc in graph.outgoing(source):
                if {source.id, target.id} & {"SRC", "SNK"}:
                    continue
                a, b = nodes[f"a{k}_{source.id}"], nodes[f"a{k}_{target.id}"]
                arcs.append(Arc(a, b, bidirectional=False))
    for k in range(last):
        for here, there in (("EB", "SB"), ("ET", "ST")):
            a, b = nodes[f"a{k}_{here}"], nodes[f"a{k + 1}_{there}"]
            arcs.extend((Arc(a, b, bidirectional=False), Arc(b, a, bidirectional=False)))
    first_sb, last_eb = nodes["a0_SB"], nodes[f"a{last}_EB"]
    yards = (("SRC", first_sb, "DY", spec.vehicles[0]), ("SNK", last_eb, "PY", spec.vehicles[1]))
    for name, above, prefix, count in yards:
        chain = [Node(name, above.x, -4.0), *(Node(f"{prefix}{i}", above.x, -5.0 - i) for i in range(count))]
        nodes.update((node.id, node) for node in chain)
        for a, b in zip([above, *chain], chain):
            arcs.extend((Arc(a, b, bidirectional=False), Arc(b, a, bidirectional=False)))
    if spec.parking:
        for name, beside, dx, base in (("DPARK", nodes["SRC"], -2.0, "SRC"), ("PPARK", nodes["SNK"], 2.0, "SNK")):
            nodes[name] = Node(name, beside.x + dx, beside.y)
            arcs.extend(
                (
                    Arc(nodes[base], nodes[name], bidirectional=False),
                    Arc(nodes[name], nodes[base], bidirectional=False),
                )
            )
    return LayoutGraph(nodes.values(), arcs)


def world_lanes(spec: LaneWorldSpec) -> tuple[LaneRef, ...]:
    """The rows of every area of `spec`, area by area, row by row."""
    found = []
    for k, area in enumerate(spec.areas):
        for row in range(area.rows):
            positions = tuple(f"a{k}_{position_id(row, column)}" for column in range(area.columns))
            found.append(
                LaneRef(
                    f"area{k}",
                    row,
                    f"a{k}_lane:{row}",
                    (f"a{k}_SA{row}", *positions, f"a{k}_EA{row}"),
                    (f"a{k}_SJ{row}", f"a{k}_EJ{row}"),
                    tuple(f"area{k}/{row * area.columns + column}" for column in range(area.columns)),
                )
            )
    return tuple(found)


def world_zones(spec: LaneWorldSpec) -> dict[str, Any]:
    """The zones of the world of `spec` as ``Explicit`` takes them: `lane_zones` of each area, ids prefixed."""

    def prefixed(member: Any, k: int) -> Any:
        return f"a{k}_{member}" if isinstance(member, str) else tuple(f"a{k}_{node}" for node in member)

    zones = {}
    for k, area in enumerate(spec.areas):
        for zone_id, zone in lane_zones(area.rows, area.columns, "lane").items():
            zones[f"a{k}_{zone_id}"] = {**zone, "members": [prefixed(member, k) for member in zone["members"]]}
    return zones


def reference_of(
    graph: LayoutGraph,
    zones: Mapping[str, Mapping[str, Any]],
    *,
    derive_corridors: bool,
    rows: Iterable[LaneRef] = (),
    parking: tuple[tuple[str, str, int], ...] = (),
    parkers: Mapping[str, set[str]] | None = None,
) -> Reference:
    """The `Reference` of a lane world: `graph`, every node of capacity 1, the zones as ``Explicit`` takes them (node
    ids and pairs of node ids as members), in their order, and no parking area. `rows` are the rows of the world's
    staging areas: no corridor with one of their nodes among its nodes is derived (ruling R1), a rule applied here from
    the rows' node ids, apart from the controller's code. `parking` are the parking areas ``(name, node id, places)``,
    whose places are the capacity of their node, and `parkers` the vehicles that take their places."""
    found = []
    for zone_id, zone in zones.items():
        ids = frozenset(m if isinstance(m, str) else seg_id(m[0], m[1]) for m in zone["members"])
        found.append((zone_id, ids, int(zone["capacity"]), bool(zone["hold_back"])))
    capacities = {node.id: 1 for node in graph.nodes}
    for _, node_id, places in parking:
        capacities[node_id] = places
    return Reference(
        graph=graph,
        capacities=capacities,
        zones=tuple(found),
        derive_corridors=derive_corridors,
        parking=parking,
        parkers=dict(parkers or {}),
        no_corridor=frozenset(node for row in rows for node in row.nodes),
    )


def support_lanes(rows: int, columns: int, area: str = "AREA") -> tuple[LaneRef, ...]:
    """The rows of a world of `tests.intralogistics.lane_support.lane_world`."""
    return tuple(
        LaneRef(
            area,
            row,
            f"lane:{row}",
            (f"SA{row}", *(position_id(row, column) for column in range(columns)), f"EA{row}"),
            (f"SJ{row}", f"EJ{row}"),
            tuple(f"{area}/{row * columns + column}" for column in range(columns)),
        )
        for row in range(rows)
    )


# --- the world ---------------------------------------------------------------------------------------------------


class CountingRest(StayInPlace):
    """Plan 1's ``StayInPlace``, counting its ``Wait`` answers."""

    def __init__(self) -> None:
        super().__init__()
        self.waits = 0

    def decide(self, view: View) -> Any:
        answer = super().decide(view)
        if isinstance(answer, Wait):
            self.waits += 1
        return answer


class CountingParkingRest(NearestParking):
    """`NearestParking`, with the counter of ``Wait`` answers that `CountingRest` has (the slot answers none: W68)."""

    def __init__(self) -> None:
        super().__init__()
        self.waits = 0

    def decide(self, view: View) -> Any:
        answer = super().decide(view)
        if isinstance(answer, Wait):
            self.waits += 1
        return answer


class LaneDispatch:
    """The dispatch slot of the random lane worlds (see the module docstring). A vehicle whose move ended at this
    instant where it started (``view.move_returned``) is not given anything at this instant; the slot then answers
    ``Wait(now + 1)`` if it has nothing else to decide, so that it is asked about it again. With `preempt`, the
    vehicles of the drop-off and pick-up fleets on a rest or make-way move with nothing queued are asked for in id order
    together with the idle ones; `preempted` counts the missions given to such a vehicle, `moved_stops` those among them
    whose start node is not the node where the move would have stopped but the next one that is not a junction of the
    row the mission enters first (W69: ``view.node(agv)`` differs from ``view.node(agv, pick_up=origin)``)."""

    listens = frozenset(
        {
            Trigger.VEHICLE_IDLE,
            Trigger.POSITION_FREED,
            Trigger.POSITION_FILLED,
            Trigger.PALLET_CREATED,
            Trigger.MISSION_RETURNED,
        }
    )

    def __init__(
        self,
        rng: random.Random,
        *,
        areas: Sequence[StagingArea],
        source: Buffer,
        sink: Buffer,
        fleets: Mapping[str, Fleet],
        ends: Mapping[str, tuple[Node, Node]],
        preempt: bool = False,
    ) -> None:
        self.preempt = preempt
        self.preempted = 0
        self.moved_stops = 0
        self.rng = rng
        self.areas = tuple(areas)
        self.source = source
        self.sink = sink
        self.fleets = fleets
        self.ends = ends
        """By through vehicle id: its aisle's ``B`` and ``T`` nodes."""

    def decide(self, view: View) -> Assign | Send | Wait | None:
        retry = False
        for name in FLEETS:
            fleet = self.fleets.get(name)
            if fleet is None:
                continue
            vehicles = view.idle_vehicles(fleet)
            moving: tuple[AGV, ...] = ()
            if self.preempt and name != "T":
                moving = tuple(agv for agv in view.moving_vehicles(fleet) if not view.queue(agv))
                vehicles = tuple(sorted((*vehicles, *moving), key=lambda agv: agv.id))
            for agv in vehicles:
                if view.move_returned(agv) is not None:
                    retry = True
                    continue
                decision = {"D": self._drop_off, "P": self._pick_up, "T": self._through}[name](view, agv)
                if decision is not None:
                    if isinstance(decision, Assign) and any(agv is other for other in moving):
                        self.preempted += 1
                        origin = decision.pallet.holder
                        if isinstance(origin, Position) and view.node(agv) != view.node(agv, pick_up=origin):
                            self.moved_stops += 1
                    return decision
        return Wait(view.now + 1.0) if retry else None

    def _drop_off(self, view: View, agv: AGV) -> Assign | None:
        pallet = next(
            (p.pallet for p in self.source.positions if p.pallet is not None and p.exit_reserved_by is None), None
        )
        if pallet is None:
            return None
        origin = pallet.holder
        assert isinstance(origin, Position)
        if not math.isfinite(view.route_cost(agv, view.node(agv, pick_up=origin), origin, loaded=False)):
            return None
        weight = float(pallet.sku.weight)
        free = [
            position
            for area in self.areas
            for position in area.positions
            if position.state is PositionState.FREE
            and area.check_reachable(position, agv, "drop_off") is None
            and math.isfinite(view.route_cost(agv, origin, position, load_weight=weight, loaded=True))
        ]
        return Assign(pallet, self.rng.choice(free), agv) if free else None

    def _pick_up(self, view: View, agv: AGV) -> Assign | None:
        destination = view.first_free(self.sink, agv)
        if destination is None:
            return None
        found: list[Pallet] = []
        for area in self.areas:
            for position in area.positions:
                pallet = position.pallet
                if (
                    pallet is None
                    or position.exit_reserved_by is not None
                    or area.check_reachable(position, agv, "pick_up") is not None
                    or not math.isfinite(view.route_cost(agv, view.node(agv, pick_up=position), position, loaded=False))
                ):
                    continue
                weight = float(pallet.sku.weight)
                if math.isfinite(view.route_cost(agv, position, destination, load_weight=weight, loaded=True)):
                    found.append(pallet)
        return Assign(self.rng.choice(found), destination, agv) if found else None

    def _through(self, view: View, agv: AGV) -> Send | None:
        bottom, top = self.ends[agv.id]
        target = top if view.node(agv) == bottom else bottom
        if not math.isfinite(view.route_cost(agv, view.node(agv), target)):
            return None
        return Send(agv, target, "rest")


@dataclass
class BuiltLaneWorld:
    env: Environment
    spec: LaneWorldSpec
    controller: ReservationController
    fleets: dict[str, Fleet]
    agvs: dict[str, AGV]
    areas: tuple[StagingArea, ...]
    source: Buffer
    sink: Buffer
    coordinator: Coordinator
    dispatch: LaneDispatch
    rest: CountingRest | CountingParkingRest
    graph: LayoutGraph
    """The graph as `world_graph` builds it, which the layout resolves and the monitor checks against."""


def traffic_policy(policy: Policy) -> Any:
    if policy == "wait_only":
        return WaitOnly()
    if policy == "standard":
        return StandardTrafficPolicy()
    raise ValueError(f"policy must be 'wait_only' or 'standard', got {policy!r}")


def build_lane_world(
    env: Environment, spec: LaneWorldSpec, *, policy: Policy, derive_corridors: bool = True
) -> BuiltLaneWorld:
    """Build the world of `spec` in `env` through ``Explicit`` and the layout's handles (see the module docstring);
    nothing is activated."""
    graph = world_graph(spec)
    env.layout.set_network(Explicit(graph, zones=world_zones(spec)))
    ref = env.layout.node
    areas = tuple(
        StagingArea(
            env=env,
            name=f"area{k}",
            rows=[[ref(f"a{k}_{position_id(r, c)}") for c in range(area.columns)] for r in range(area.rows)],
            access=[(ref(f"a{k}_SA{r}"), ref(f"a{k}_EA{r}")) for r in range(area.rows)],
            pitch=(1.0, 1.0),
            margin=(0.25, 0.25),
            heading=0.0,
        )
        for k, area in enumerate(spec.areas)
    )
    drop_offs, pick_ups, through = spec.vehicles
    source = Buffer(env=env, name="source", node=ref("SRC"), capacity=max(1, drop_offs), source=[SKU_A])
    sink = Buffer(env=env, name="sink", node=ref("SNK"), capacity=max(1, pick_ups), sink=True)
    controller = ReservationController(
        env=env, graph=env.layout.graph(), policy=traffic_policy(policy), derive_corridors=derive_corridors
    )
    starts: dict[str, list[str]] = {
        "D": [f"DY{i}" for i in range(drop_offs)],
        "P": [f"PY{i}" for i in range(pick_ups)],
        "T": [],
    }
    aisle_ends: dict[str, tuple[str, str]] = {}
    count = len(spec.areas)
    for i in range(through):
        side = "S" if (i // count) % 2 == 0 else "E"
        bottom, top = f"a{i % count}_{side}B", f"a{i % count}_{side}T"
        starts["T"].append(bottom)
        aisle_ends[f"T-{i}"] = (bottom, top)
    fleets: dict[str, Fleet] = {}
    agvs: dict[str, AGV] = {}
    parking: dict[str, ParkingArea] = {}
    if spec.parking:
        for name, node, count in (("D", "DPARK", drop_offs), ("P", "PPARK", pick_ups)):
            parking[name] = ParkingArea(env=env, name=node.lower(), node=ref(node), capacity=count)
    for index, name in enumerate(FLEETS):
        if not starts[name]:
            continue
        kind = AGVType(
            name=name,
            speed_profile=(
                TrapezoidalProfile(max_speed=spec.speeds[index], acceleration=ACCELERATION, deceleration=ACCELERATION)
                if spec.kinematic
                else Steady(spec.speeds[index])
            ),
            battery_capacity=None,
            load_time=1.0,
            unload_time=1.0,
            length=LONG_LENGTH if spec.long else spec.lengths[index],
            min_gap=MIN_GAP if spec.kinematic else 0.0,
        )
        members = [
            AGV(env=env, agv_type=kind, agv_id=f"{name}-{i}", initial_node=ref(node))
            for i, node in enumerate(starts[name])
        ]
        agvs.update((agv.id, agv) for agv in members)
        fleets[name] = Fleet(
            env=env,
            graph=env.layout.graph(),
            vehicles=members,
            parking_areas=[parking[name]] if name in parking else [],
            traffic_controller=controller,
            name=name,
        )
    network = env.layout.prepare().network
    ends = {
        agv_id: (network.node(ref(bottom).address), network.node(ref(top).address))
        for agv_id, (bottom, top) in aisle_ends.items()
    }
    rest = CountingParkingRest() if spec.parking else CountingRest()
    dispatch = LaneDispatch(
        env.rng(STREAM), areas=areas, source=source, sink=sink, fleets=fleets, ends=ends, preempt=spec.preempt
    )
    coordinator = Coordinator(
        env=env, fleets=list(fleets.values()), controller=Controller(dispatch=dispatch, rest=rest), name="coordinator"
    )
    return BuiltLaneWorld(env, spec, controller, fleets, agvs, areas, source, sink, coordinator, dispatch, rest, graph)


# --- the monitor -------------------------------------------------------------------------------------------------

LANE_FEATURES = (
    "a drop-off in a row",
    "a pick-up from a row",
    "a wait for a row",
    "two rows of one area held at once",
    "a drop-off side and a pick-up side at once",
    "a junction passed while a vehicle waits for its row",
    "a row left while a vehicle waits for it",
    "a rest move out of a row",
    "a make-way move",
    "a make-way move out of a row",
    "a step aside",
    "a give-up",
    "a stuck wait",
    "a deadlock resolved",
    "a deadlock with a row",
    "a deadlock unresolved",
    "a move that ended where it started",
    "a Wait answer of the rest slot",
    "a row held without a mission beyond the bound",
    "two areas",
    "a rest move to a parking area",
    "a mission that pre-empted a rest or make-way move",
    "a trip to another fleet's parking node",
)
"""What a run of a lane world can exercise; `LaneMonitor.features` holds those a run did."""


class LaneMonitor(TrafficMonitor):
    """Plan 1's traffic monitor (`TrafficMonitor`: the replay of the deltas from the first event and from the initial
    state, as ``FullReplay`` does; ``PalletInvariants``; the body model and, under a ``ReservationController``, every
    admission, holding, ledger and wait check) with the geometry of `reference`, plus the lane checks, after every
    event, for each row of `lanes`:

    - at most one vehicle on a row's nodes (its body surely on a row node or on a segment between two of them);
    - a vehicle enters (starts a move onto) a position node whose position holds a pallet only to pick that pallet up:
      unloaded, its mission's origin that position;
    - no ``traffic.wait_started`` whose resources include a row's zone, of a vehicle standing on that row's access
      nodes or junctions, or standing on no node;
    - a vehicle that leaves a row (arrives on a junction from its access node) entered it by that access node.

    A wait's resources are every item of its claim not yet held, blocked or not, and the claim onto a junction always
    carries the row's zone, so a wait counts as a wait for a row (`lane_waits`) only when another vehicle holds the zone
    it needs (the replayed zone's ``reserved_by``). With the rows of a staging area in the reference's `no_corridor`
    (`reference_of`), the monitor's check that the controller derives exactly the reference's corridors covers ruling
    R1. It counts the ``traffic.deadlock`` reports
    (each with its action and whether a row is involved: a vehicle of the set holds a row's zone, or needs one that
    another holds), and the episodes in which a vehicle with no mission in progress stood on a row's nodes for longer
    than `bound` seconds (ruling R4): `held` lists them as ``(vehicle, zone, since, duration, delayed)``, `delayed` true
    when the vehicle stood out a retry delay of a give-up during the episode (``Fleet.delayed``: a mission's
    ``TRAFFIC_WAIT`` or a charge's ``CHARGING_WAIT``). An episode still open when the run ends is closed by
    :meth:`close`. ``features`` holds the `LANE_FEATURES` the run exercised."""

    def __init__(
        self,
        env: Environment,
        controller: Any,
        fleets: Sequence[Fleet],
        agvs: Mapping[str, AGV],
        *,
        reference: Reference,
        lanes: Iterable[LaneRef],
        extents: Mapping[str, float],
        plain: Collection[str],
        bound: float = HELD_BOUND,
        replay: bool = True,
        parking_of: Mapping[str, str] | None = None,
    ) -> None:
        self._given = reference
        self.parking_of = dict(parking_of or {})
        self.foreign_parking_trips = 0
        self.lanes = tuple(lanes)
        self.bound = bound
        self.lane_of: dict[str, int] = {}
        self.position_at: dict[str, str] = {}  # position node id -> position id
        self.gates: dict[str, set[int]] = {}  # access node or junction id -> the rows it belongs to
        self.access_of: dict[
            str, list[tuple[int, str]]
        ] = {}  # junction id -> (row, its access node) of each row it serves
        for index, lane in enumerate(self.lanes):
            self.lane_of.update((node, index) for node in lane.nodes)
            self.position_at.update(zip(lane.nodes[1:-1], lane.positions, strict=True))
            for node in (lane.nodes[0], lane.nodes[-1], *lane.junctions):
                self.gates.setdefault(node, set()).add(index)
            self.access_of.setdefault(lane.junctions[0], []).append((index, lane.nodes[0]))
            self.access_of.setdefault(lane.junctions[1], []).append((index, lane.nodes[-1]))
        self.zone_lane = {lane.zone: index for index, lane in enumerate(self.lanes)}
        self.lane_waits = 0
        self.row_waits: dict[str, str] = {}  # vehicle -> the zone its open wait for a row needs
        self.deadlocks: list[tuple[str, bool]] = []
        self.held: list[tuple[str, str, float, float, bool]] = []
        self.features: set[str] = set()
        self._arcs: dict[str, tuple[str, str]] = {}
        self._entered: dict[str, tuple[int, str]] = {}
        self._episodes: dict[str, list[Any]] = {}  # vehicle -> [zone, since, delayed]
        super().__init__(env, controller, fleets, agvs, extents=extents, plain=plain, replay=replay)
        if len({lane.area for lane in self.lanes}) > 1:
            self.features.add("two areas")

    def _reference(self) -> Reference:
        return self._given

    def on(self, event: Any) -> None:
        failed = self.failed
        super().on(event)
        if failed or self.bodies is None:
            return
        t = float(self.env.now)
        if isinstance(event, AgvMoveStarted):
            self._entering(event)
            self._arcs[event.agv] = (event.from_node, event.to_node)
        elif isinstance(event, AgvMoveEnded):
            self._arrived(event)
        elif isinstance(event, TrafficWaitStarted):
            self._wait(event)
        elif isinstance(event, TrafficWaitEnded):
            self.row_waits.pop(event.agv, None)
            if event.reason == "gave_up":
                self.features.add("a give-up")
            elif event.reason == "stepped_aside":
                self.features.add("a step aside")
        elif isinstance(event, TrafficWaitStuck):
            self.features.add("a stuck wait")
        elif isinstance(event, TrafficDeadlock):
            self._deadlock(event)
        elif isinstance(event, AgvRouted) and event.reason in ("rest", "make_way"):
            if event.reason == "make_way":
                self.features.add("a make-way move")
            if event.nodes and event.nodes[0] in self.lane_of:
                self.features.add(
                    "a rest move out of a row" if event.reason == "rest" else "a make-way move out of a row"
                )
        elif isinstance(event, ParkingEntered):
            self.features.add("a rest move to a parking area")
        elif isinstance(event, PalletMoved):
            if event.target in self.position_at.values():
                self.features.add("a drop-off in a row")
            if event.source in self.position_at.values():
                self.features.add("a pick-up from a row")
        if not isinstance(event, RunFailed):
            self._occupancy(t)

    # The checks

    def _check_trips(self) -> None:
        """Plan 1's check that a trip to park holds a slot, but for a trip of a vehicle to the parking node of another
        fleet (M5 of the review of stage 4): a make-way move may end there, a known limit of plan 1's make-way search
        (the vehicle takes room on the node that the other fleet's reservations count on and holds no place of its own),
        which is no lane rule. Such a trip is counted (`foreign_parking_trips`) and not checked; a trip to the vehicle's
        own area's node is."""
        assert self.bodies is not None
        nodes = {node for node, _ in self.areas.values()}
        for agv_id, goal in list(self._trips.items()):
            own = self.parking_of.get(agv_id)
            if own is None or goal == own or goal not in nodes:
                continue
            del self._trips[agv_id]
            if self.bodies[agv_id].at != goal and self._travel_state(agv_id) == "UNLOADED_TRAVEL":
                if not self._on_mission(agv_id):
                    self.foreign_parking_trips += 1
                    self.features.add("a trip to another fleet's parking node")
        super()._check_trips()

    def _entering(self, event: AgvMoveStarted) -> None:
        position = self.position_at.get(event.to_node)
        if position is None:
            return
        holder = position.rsplit("/", 1)[0]
        if position not in self.state.get(holder, {}).get("pallets", {}):
            return
        state = self.state[event.agv]
        mission = state.get("mission")
        if state.get("pallet") is not None or mission is None or mission.get("origin") != position:
            self.violation("LANE entered a position holding a pallet, not to pick it up", event.agv, position)

    def _arrived(self, event: AgvMoveEnded) -> None:
        arc = self._arcs.pop(event.agv, None)
        if arc is None or event.node != arc[1]:
            return  # a move that did not arrive
        source, target = arc
        if target in self.lane_of and source not in self.lane_of:  # into a row from its junction
            self._entered[event.agv] = (self.lane_of[target], target)
        elif target in self.access_of and source in self.lane_of:  # out of a row onto a junction
            for row, access in self.access_of[target]:  # a junction may serve several rows: the one whose access it is
                if source == access:
                    if self._entered.pop(event.agv, None) != (row, access):
                        self.violation("LANE left a row by the other access node", event.agv, access)
                    if self._waited_for(row, event.agv):
                        self.features.add("a row left while a vehicle waits for it")
        if target in self.access_of and source not in self.lane_of:  # onto a junction from outside the row
            if any(self._waited_for(row, event.agv) for row, _ in self.access_of[target]):
                self.features.add("a junction passed while a vehicle waits for its row")

    def _needs(self, agv: str) -> set[str]:
        wait = self.waits.get(agv)
        return set() if wait is None else {item[1] for item in wait.items}

    def _waited_for(self, row: int, other_than: str) -> bool:
        """Whether a vehicle other than `other_than` has an open wait for `row`, its zone held by another."""
        zone = self.lanes[row].zone
        return any(needed == zone for agv, needed in self.row_waits.items() if agv != other_than)

    def _held_by_another(self, resource: str, agv: str) -> bool:
        return bool(set(self.state.get(resource, {}).get("reserved_by", ())) - {agv})

    def _wait(self, event: TrafficWaitStarted) -> None:
        needed = [resource for resource in event.resources if resource in self.zone_lane]
        if not needed:
            return
        assert self.bodies is not None
        at = self.bodies[event.agv].at
        for zone in needed:
            if at is None:
                self.violation("LANE waited for a row standing on no node", event.agv, zone)
            elif self.zone_lane[zone] in self.gates.get(at, ()):
                self.violation("LANE waited for a row on its access node or junction", event.agv, at)
        held = [zone for zone in needed if self._held_by_another(zone, event.agv)]
        if held:
            self.lane_waits += 1
            self.row_waits[event.agv] = held[0]
            self.features.add("a wait for a row")

    def _deadlock(self, event: TrafficDeadlock) -> None:
        """A row is involved when its zone is held (the replayed zone's ``reserved_by``) by a vehicle of the set, or
        held by any vehicle and needed by a vehicle of the set; a zone that a claim needs and nobody holds blocks
        nothing (a claim onto a junction needs the row's zone whether or not the row is free)."""
        held = {zone for zone in self.zone_lane if self.state.get(zone, {}).get("reserved_by")}
        involved = any(
            self._needs(agv) & held or any(agv in self.state[zone]["reserved_by"] for zone in held)
            for agv in event.agvs
        )
        self.deadlocks.append((event.action, involved))
        if event.action == "unresolved":
            self.features.add("a deadlock unresolved")
        else:
            self.features.add("a deadlock resolved")
        if involved:
            self.features.add("a deadlock with a row")

    def _occupancy(self, t: float) -> None:
        assert self.bodies is not None
        inside: dict[int, list[str]] = {}
        on_row: dict[str, int] = {}
        for agv_id, body in self.bodies.items():
            if body.at is None and body.arc is None:
                continue
            sure_n, _, sure_s, _ = body.occupancy(t)
            rows = {self.lane_of[n] for n in sure_n if n in self.lane_of}
            rows.update(index for index, lane in enumerate(self.lanes) if lane.segments & set(sure_s))
            for row in rows:
                inside.setdefault(row, []).append(agv_id)
                on_row[agv_id] = row
        for row, who in inside.items():
            if len(who) > 1:
                self.violation("LANE two vehicles on a row's nodes", self.lanes[row].zone, sorted(who))
        by_area: dict[str, list[int]] = {}
        for row in inside:
            by_area.setdefault(self.lanes[row].area, []).append(row)
        for rows in by_area.values():
            if len(rows) > 1:
                self.features.add("two rows of one area held at once")
                sides = {self._entered.get(agv, (None, ""))[1] for row in rows for agv in inside[row]}
                if any(self.lanes[r].nodes[0] in sides for r in rows) and any(
                    self.lanes[r].nodes[-1] in sides for r in rows
                ):
                    self.features.add("a drop-off side and a pick-up side at once")
        for agv_id in self.bodies:
            row = on_row.get(agv_id)
            zone = None if row is None or self.state[agv_id].get("mission") is not None else self.lanes[row].zone
            episode = self._episodes.get(agv_id)
            if episode is not None and episode[0] != zone:
                self._end(agv_id, t)
                episode = None
            if zone is not None:
                agv = self.agvs[agv_id]
                delayed = agv.fleet is not None and agv.fleet.delayed(agv)
                if episode is None:
                    self._episodes[agv_id] = [zone, t, delayed]
                elif delayed:
                    episode[2] = True

    def _end(self, agv_id: str, t: float) -> None:
        zone, since, delayed = self._episodes.pop(agv_id)
        if t - since > self.bound:
            self.held.append((agv_id, zone, since, t - since, delayed))
            self.features.add("a row held without a mission beyond the bound")

    def close(self, t: float) -> None:
        """End the open episodes of rows held without a mission at `t`, the end of the run."""
        for agv_id in sorted(self._episodes):
            self._end(agv_id, t)


def lane_monitor(world: BuiltLaneWorld, *, derive_corridors: bool = True) -> LaneMonitor:
    """The `LaneMonitor` of a built random lane world, its reference built from the spec (`world_graph`,
    `world_zones`, `world_lanes`)."""
    spec = world.spec
    lanes = world_lanes(spec)
    areas = (
        {"D": ("dpark", "DPARK", spec.vehicles[0]), "P": ("ppark", "PPARK", spec.vehicles[1])} if spec.parking else {}
    )
    reference = reference_of(
        world_graph(spec),
        world_zones(spec),
        derive_corridors=derive_corridors,
        rows=lanes,
        parking=tuple(areas.values()),
        parkers={
            agv_id: set() for agv_id, agv in world.agvs.items() if agv.fleet is not None and agv.fleet.id in areas
        },
    )
    return LaneMonitor(
        world.env,
        world.controller,
        list(world.fleets.values()),
        world.agvs,
        reference=reference,
        lanes=lanes,
        extents={agv.id: agv.agv_type.length + agv.agv_type.min_gap for agv in world.agvs.values()},
        plain=set() if spec.kinematic else set(world.agvs),
        parking_of={
            agv_id: areas[agv.fleet.id][1]
            for agv_id, agv in world.agvs.items()
            if agv.fleet is not None and agv.fleet.id in areas
        },
    )


# --- runs --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LaneRunRecord:
    """What a run of a random lane world shows.

    `outcome` is ``"returned"`` (the run reached its horizon or ran out of events), ``"failed"`` (a ``RunFailure``,
    `failure` its kind and time) or ``"unended"`` (stopped after `STEP_LIMIT` SimPy steps). `events` counts the domain
    events, `steps` the SimPy steps; `violations` are the monitor's, as text. `lane_waits` counts the waits for a row
    whose zone another vehicle holds (as `LaneMonitor` reads them), `lane_deadlocks` the deadlock reports with a row
    involved, `deadlocks` every report as ``(action, row involved)``. `returned_moves` counts the rest and make-way
    moves that ended where they started, `rest_waits` the rest slot's ``Wait`` answers; `held` and `held_delayed` the
    rows held without a mission longer than `HELD_BOUND`, apart and in a retry delay (R4), `longest_hold` the longest
    such episode, 0 without one; `concluded` the missions concluded and `last_concluded` the time of the last, 0
    without one; `preempted` the missions given to a vehicle on a rest or make-way move, `foreign_parking_trips` the
    trips of a vehicle to the parking node of another fleet (M5, counted and not checked by `LaneMonitor`), `drawn`
    the features of the world (`LaneWorldSpec.drawn`), `moved_stops` the pre-empting missions whose start node W69
    moved past a junction of their row."""

    outcome: str
    failure: tuple[str, float] | None
    events: int
    violations: tuple[str, ...]
    lane_waits: int
    lane_deadlocks: int
    features: frozenset[str]
    returned_moves: int
    rest_waits: int
    steps: int = 0
    now: float = 0.0
    waits: int = 0
    deadlocks: tuple[tuple[str, bool], ...] = ()
    held: int = 0
    held_delayed: int = 0
    longest_hold: float = 0.0
    concluded: int = 0
    aisles: str = ""
    last_concluded: float = 0.0
    preempted: int = 0
    foreign_parking_trips: int = 0
    drawn: tuple[str, ...] = ()
    moved_stops: int = 0


class StepLimit(Exception):
    """A run went past its bound of SimPy steps."""


def _count_returns(fleet: Fleet, counts: Counter[str]) -> None:
    """Count, by purpose, the rest and make-way moves of `fleet` whose travel ended by itself where it started (as
    ``View.move_returned`` names them)."""
    travels = fleet.executor.travels
    original = travels.travel

    def travel(agv, goal, *, loaded, purpose="travel", tail=(), original=original):
        start = agv.current_node
        outcome = yield from original(agv, goal, loaded=loaded, purpose=purpose, tail=tail)
        if purpose in ("rest", "make_way") and agv.current_node == start:
            counts[purpose] += 1
        return outcome

    travels.travel = travel


def bounded(env: Environment, limit: int) -> list[int]:
    """Wrap `env`'s step, after activation, so that step ``limit + 1`` raises `StepLimit`; returns the one-element
    list that counts the steps."""
    steps = [0]
    inner = env.step

    def step() -> None:
        steps[0] += 1
        if steps[0] > limit:
            raise StepLimit(limit)
        inner()

    env.step = step  # type: ignore[method-assign]
    return steps


def run_lane_world(
    spec: LaneWorldSpec,
    *,
    policy: Policy,
    derive_corridors: bool = True,
    step_limit: int = STEP_LIMIT,
) -> LaneRunRecord:
    """Build and run `spec` under ``ReservationController`` with `policy`, the `LaneMonitor` watching, to its horizon
    or its failure, within `step_limit` SimPy steps."""
    env = Environment(seed=spec.seed, log_level="CRITICAL")
    with env:
        world = build_lane_world(env, spec, policy=policy, derive_corridors=derive_corridors)
        monitor = lane_monitor(world, derive_corridors=derive_corridors)
        returned: Counter[str] = Counter()
        for fleet in world.fleets.values():
            _count_returns(fleet, returned)
        concluded = [0, 0.0]

        def conclude(event: MissionConcluded) -> None:
            concluded[0] += 1
            concluded[1] = float(event.t)

        env.bus.subscribe(conclude, (MissionConcluded,))
        env.activate()
        steps = bounded(env, step_limit)
        horizon = env.timeout(spec.horizon)
        failure = None
        outcome = "returned"
        try:
            env.run(until=horizon)
        except RunFailure as error:
            failure, outcome = (error.kind, float(env.now)), "failed"
            monitor.at_failure(error)
        except StepLimit:
            outcome = "unended"
        if outcome == "returned" and all(entry[-1] is horizon for entry in env._queue):
            monitor.final()
        monitor.close(float(env.now))
        if returned:
            monitor.features.add("a move that ended where it started")
        if world.rest.waits:
            monitor.features.add("a Wait answer of the rest slot")
        if world.dispatch.preempted:
            monitor.features.add("a mission that pre-empted a rest or make-way move")
        held = [episode for episode in monitor.held if not episode[4]]
        snapshot = env.entities.snapshot()
        return LaneRunRecord(
            outcome=outcome,
            failure=failure,
            events=monitor.events,
            violations=tuple(f"{at:.3f} {what} {details!r}" for at, what, *details in monitor.violations),
            lane_waits=monitor.lane_waits,
            lane_deadlocks=sum(involved for _, involved in monitor.deadlocks),
            features=frozenset(monitor.features),
            returned_moves=sum(returned.values()),
            rest_waits=world.rest.waits,
            steps=steps[0],
            now=float(env.now),
            waits=sum(int(snapshot[fleet.id]["waits"]) for fleet in world.fleets.values()),
            deadlocks=tuple(monitor.deadlocks),
            held=len(held),
            held_delayed=len(monitor.held) - len(held),
            longest_hold=max((episode[3] for episode in monitor.held), default=0.0),
            concluded=int(concluded[0]),
            aisles=spec.aisles,
            last_concluded=float(concluded[1]),
            preempted=world.dispatch.preempted,
            foreign_parking_trips=monitor.foreign_parking_trips,
            drawn=spec.drawn,
            moved_stops=world.dispatch.moved_stops,
        )


__all__ = [
    "AISLES",
    "FEATURES",
    "HELD_BOUND",
    "HORIZON",
    "LANE_FEATURES",
    "STEP_LIMIT",
    "STREAM",
    "AreaSpec",
    "BuiltLaneWorld",
    "CountingParkingRest",
    "LaneDispatch",
    "LaneMonitor",
    "LaneRef",
    "LaneRunRecord",
    "LaneWorldSpec",
    "build_lane_world",
    "lane_monitor",
    "lane_world_spec",
    "reference_of",
    "run_lane_world",
    "support_lanes",
    "world_graph",
    "world_lanes",
    "world_zones",
    "without_features",
]
