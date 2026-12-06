"""The lane world of the tests of staging areas and lanes (plan 2, Tasks 25 to 27): a staging area between a start
aisle and an end aisle, a source below the start aisle, a sink below the end aisle, fleets under one coordinator.

The geometry, with ``R`` rows, ``C`` columns and ``xe = C + 3``, in metres:

- the position of row ``r`` and column ``c`` is the node ``P{r}_{c}`` at ``(2 + c, 2r)``; the start access node of
  row ``r`` is ``SA{r}`` at ``(1, 2r)`` and its end access node ``EA{r}`` at ``(C + 2, 2r)``; the area ``AREA`` drops
  off from the start side and picks up from the end side;
- the start aisle runs at x = 0 from ``SB`` ``(0, -2)`` through the junctions ``SJ{r}`` ``(0, 2r)`` to ``ST``
  ``(0, 2R)``; the end aisle at x = xe from ``EB`` through ``EJ{r}`` to ``ET``; two-way roads join ``SB`` to ``EB``
  below the area and ``ST`` to ``ET`` above it;
- the source buffer ``source`` is on ``SRC`` ``(0, -4)``, joined both ways to ``SB``; the sink buffer ``sink`` is on
  ``SNK`` ``(xe, -4)``, joined both ways to ``EB``.

`aisles` chooses the aisles:

- ``"loop"``: each aisle is one-way upwards (``SB`` to ``ST``, ``EB`` to ``ET``) with a one-way return aisle downwards
  2 m outside it: ``ST -> SRT -> SR{R-1} -> ... -> SR0 -> SRB -> SB`` at x = -2 and ``ET -> ERT -> ER{R-1} -> ... ->
  ERB -> EB`` at x = xe + 2. A vehicle waiting for row ``r`` from below stands on ``SJ{r-1}`` (``SB`` for row 0);
- ``"two_way"``: each aisle is a two-way chain, as the companion's backbones, with no return aisle;
- ``"crossing"``: the aisles of ``"loop"``, and at each junction a feeder from the return aisle, one-way:
  ``SR{r} -> SF{r} -> SJ{r}`` with ``SF{r}`` at ``(-1, 2r)``, and ``ER{r} -> EF{r} -> EJ{r}`` with ``EF{r}`` at
  ``(xe + 1, 2r)``. Each junction then has four neighbours, and a vehicle that comes down the return aisle for a row
  waits on the feeder while through traffic passes the junction along the aisle.

`zone`: ``"lane"`` declares, for each row, the zone ``lane:{r}`` of capacity 1 with hold-back over ``SA{r}``, the
positions and ``EA{r}`` and the segments between them (D1, W37); ``"positions"`` the same zone over the positions and
the segments between them only (the companion's G-34 before W37), which the area refuses at activation; ``"none"`` no
zone, also refused.

Every arc has its chord length, a whole number of metres, and every vehicle runs at a constant 1 m/s with load and
unload times of 1 s and no battery, so every time is a whole number of seconds.

`fleets` maps a fleet's name to the start nodes of its vehicles, one vehicle per node given (a node may be given once
per fleet only where its capacity allows); vehicle ``i`` of fleet ``F`` is ``F-{i}``. The default is a fleet ``B`` of
one vehicle on ``SRC`` and a fleet ``C`` of one vehicle on ``SNK``. Every vehicle has one type, ``lane``. The fleets
share one traffic controller, ``ReservationController(policy=policy, derive_corridors=derive_corridors)`` for
`controller` ``"reservation"`` or free flow for ``"free"``, and join one coordinator whose controller has no slot (a
test sets ``world.coordinator.controller``). Nothing is activated.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic import TrafficController, TrafficPolicy
from simulatte.layout import Explicit, NodeRef

from tests.intralogistics.pallet_support import SKU_A

LaneZone = Literal["lane", "positions", "none"]
Aisles = Literal["loop", "two_way", "crossing"]


class Steady:
    """A speed profile without limits: a constant `speed` in m/s."""

    def __init__(self, speed: float = 1.0) -> None:
        self.speed = speed

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        speed = self.speed if speed_limit is None else min(self.speed, speed_limit)
        return distance / speed


LANE_TYPE = AGVType(
    name="lane", speed_profile=Steady(), battery_capacity=None, load_time=1.0, unload_time=1.0, length=0.0
)
"""The type of every vehicle of a lane world."""


@dataclass
class LaneWorld:
    """A lane world, not activated: the environment, the area, the buffers, the fleets and vehicles by name, the
    coordinator and the shared traffic controller."""

    env: Environment
    area: StagingArea
    source: Buffer
    sink: Buffer
    fleets: dict[str, Fleet]
    vehicles: dict[str, AGV]
    coordinator: Coordinator
    traffic: TrafficController | None

    def ref(self, node_id: str) -> NodeRef:
        """The handle of node `node_id`, for constructors."""
        return self.env.layout.node(node_id)

    def node(self, node_id: str) -> Node:
        """The canonical node `node_id`; prepares the layout if it is not prepared yet."""
        return self.env.layout.prepare().network.node(self.ref(node_id).address)


def position_id(row: int, column: int) -> str:
    """The node of the position at `row`, `column`."""
    return f"P{row}_{column}"


def lane_graph(rows: int, columns: int, aisles: Aisles) -> LayoutGraph:
    """The graph of a lane world (see the module's docstring)."""
    if aisles not in ("loop", "two_way", "crossing"):
        raise ValueError(f"aisles must be 'loop', 'two_way' or 'crossing', got {aisles!r}")
    xe = float(columns + 3)
    top = 2.0 * rows
    nodes: dict[str, Node] = {}
    arcs: list[Arc] = []

    def node(name: str, x: float, y: float) -> None:
        nodes[name] = Node(name, x, y)

    def two_way(a: str, b: str) -> None:
        arcs.append(Arc(nodes[a], nodes[b], bidirectional=True))

    def one_way(a: str, b: str) -> None:
        arcs.append(Arc(nodes[a], nodes[b], bidirectional=False))

    for row in range(rows):
        y = 2.0 * row
        chain = [f"SA{row}", *(position_id(row, column) for column in range(columns)), f"EA{row}"]
        for index, name in enumerate(chain):
            node(name, 1.0 + index, y)
        for a, b in zip(chain, chain[1:]):
            two_way(a, b)
    for side, x, out in (("S", 0.0, -2.0), ("E", xe, 2.0)):
        node(f"{side}B", x, -2.0)
        for row in range(rows):
            node(f"{side}J{row}", x, 2.0 * row)
        node(f"{side}T", x, top)
        aisle = [f"{side}B", *(f"{side}J{row}" for row in range(rows)), f"{side}T"]
        for a, b in zip(aisle, aisle[1:]):
            (two_way if aisles == "two_way" else one_way)(a, b)
        for row in range(rows):
            two_way(f"{side}J{row}", f"{side}A{row}")
        if aisles != "two_way":
            node(f"{side}RB", x + out, -2.0)
            for row in range(rows):
                node(f"{side}R{row}", x + out, 2.0 * row)
            node(f"{side}RT", x + out, top)
            back = [
                f"{side}T",
                f"{side}RT",
                *(f"{side}R{row}" for row in reversed(range(rows))),
                f"{side}RB",
                f"{side}B",
            ]
            for a, b in zip(back, back[1:]):
                one_way(a, b)
        if aisles == "crossing":
            for row in range(rows):
                node(f"{side}F{row}", x + out / 2, 2.0 * row)
                one_way(f"{side}R{row}", f"{side}F{row}")
                one_way(f"{side}F{row}", f"{side}J{row}")
    two_way("SB", "EB")
    two_way("ST", "ET")
    node("SRC", 0.0, -4.0)
    node("SNK", xe, -4.0)
    two_way("SRC", "SB")
    two_way("SNK", "EB")
    return LayoutGraph(nodes.values(), arcs)


def lane_zones(rows: int, columns: int, zone: LaneZone) -> dict[str, Any]:
    """The zones of a lane world: the zone ``lane:{r}`` of each row for ``"lane"`` and ``"positions"``, none for
    ``"none"``."""
    if zone not in ("lane", "positions", "none"):
        raise ValueError(f"zone must be 'lane', 'positions' or 'none', got {zone!r}")
    if zone == "none":
        return {}
    zones = {}
    for row in range(rows):
        chain = [position_id(row, column) for column in range(columns)]
        if zone == "lane":
            chain = [f"SA{row}", *chain, f"EA{row}"]
        members: list[Any] = [*chain, *zip(chain, chain[1:])]
        zones[f"lane:{row}"] = {"members": members, "capacity": 1, "hold_back": True}
    return zones


def lane_world(
    env: Environment,
    *,
    rows: int = 3,
    columns: int = 4,
    zone: LaneZone = "lane",
    aisles: Aisles = "loop",
    controller: Literal["reservation", "free"] = "reservation",
    policy: TrafficPolicy | None = None,
    derive_corridors: bool = True,
    fleets: Mapping[str, Sequence[str]] | None = None,
    no_corridor: Sequence[str] = (),
) -> LaneWorld:
    """A lane world declared on `env`'s layout (see the module's docstring); nothing is activated."""
    if controller not in ("reservation", "free"):
        raise ValueError(f"controller must be 'reservation' or 'free', got {controller!r}")
    env.layout.set_network(Explicit(lane_graph(rows, columns, aisles), zones=lane_zones(rows, columns, zone)))
    ref = env.layout.node
    area = StagingArea(
        env=env,
        name="AREA",
        rows=[[ref(position_id(row, column)) for column in range(columns)] for row in range(rows)],
        access=[(ref(f"SA{row}"), ref(f"EA{row}")) for row in range(rows)],
        pitch=(1.0, 1.0),
        margin=(0.25, 0.25),
        heading=0.0,
    )
    source = Buffer(env=env, name="source", node=ref("SRC"), capacity=rows * columns, source=[SKU_A])
    sink = Buffer(env=env, name="sink", node=ref("SNK"), capacity=rows * columns, sink=True)
    traffic: TrafficController | None = None
    if controller == "reservation":
        traffic = ReservationController(
            env=env, graph=env.layout.graph(), policy=policy, derive_corridors=derive_corridors, no_corridor=no_corridor
        )
    starts = {"B": ("SRC",), "C": ("SNK",)} if fleets is None else fleets
    built: dict[str, Fleet] = {}
    vehicles: dict[str, AGV] = {}
    for name, nodes in starts.items():
        members = [
            AGV(env=env, agv_type=LANE_TYPE, agv_id=f"{name}-{index}", initial_node=ref(node))
            for index, node in enumerate(nodes)
        ]
        vehicles.update((agv.id, agv) for agv in members)
        built[name] = Fleet(env=env, graph=env.layout.graph(), vehicles=members, traffic_controller=traffic, name=name)
    coordinator = Coordinator(env=env, fleets=list(built.values()), controller=Controller())
    return LaneWorld(env, area, source, sink, built, vehicles, coordinator, traffic)
