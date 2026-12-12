"""Map workloads of the Studio bench: a fleet that really moves on a declared transport network.

``--workload fleet100``: 100 vehicles on a 20 x 20 ``Lattice`` (5 m spacing) under ``ReservationController``,
carrying crates between 12 sites placed on lattice nodes; each site is a source ``Buffer`` and a sink ``Buffer`` on its
node, and a ``Coordinator`` gives the requests to the nearest idle vehicle. Every vehicle type has a ``length``, which
the controller requires; the floor is held, vehicles wait for each other and some are idle.

``--workload lanes1000``: 1,000 vehicles on 50 parallel ``Lanes`` of 100 m with the default controller
(``FreeFlowController``), one ``Fleet`` per lane under one ``Coordinator``, with a source and a sink buffer at each end
of every lane. Reservation control would allow one vehicle per node at a time, and 20 vehicles share each lane; the
workload is for the renderer, not a transport-throughput model.

``--workload plant100``: a plant of 100 vehicles on a network declared by ``Explicit`` under ``ReservationController``
with ``StandardTrafficPolicy``: four racks of 500 slots (2,000 slots, 60 % holding a pallet at the start), eight
stands refilled 30 s after each pick-up, four staging areas of 3 by 11 whose rows are lanes, four docks whose trucks
of 33 positions arrive when the previous one has departed full, and three fleets (40 forklifts from the stands to the
racks, 40 forklifts from the racks to the staging areas, 20 loaders from the staging areas to the trucks), each with a
parking area and a charging station and no battery. The controller written here gives each idle vehicle a mission
from a random pallet its fleet picks up to a random free position its fleet drops off at, and parks the others
(``NearestParking``). It prints the outcome and exits 1, naming the kind, when the run ends with a ``RunFailure``.

Each writes a recording at ``--output`` (default under ``/tmp/studio-map-bench``), checks and verifies it, and prints
the path and size. Run from the repository root with ``uv run python studio/bench/glyphs.py``.
"""

from __future__ import annotations

import argparse
import math
import random
from collections.abc import Callable, Generator, Sequence
from enum import StrEnum
from pathlib import Path

from simulatte import Environment, RunFailure, Trace, TraceRecorder
from simulatte.intralogistics import (
    AGV,
    SKU,
    AGVType,
    Arc,
    Assign,
    Buffer,
    ChargingStation,
    Controller,
    Coordinator,
    Dock,
    Fleet,
    Holder,
    LayoutGraph,
    LiftSpeeds,
    Mission,
    MissionRules,
    NearestIdle,
    NearestParking,
    Node,
    Pallet,
    ParkingArea,
    Position,
    Rack,
    ReservationController,
    StagingArea,
    Stand,
    StandardTrafficPolicy,
    TrapezoidalProfile,
    Trigger,
    Truck,
    View,
    create_pallet,
)
from simulatte.layout import Address, Explicit, Grid, Lanes, Lattice

OUTPUT = Path("/tmp/studio-map-bench")


def lattice_node(env: Environment, i: int, j: int):
    return env.layout.node_at(Address({"kind": "lattice", "i": i, "j": j}))


def site(env: Environment, name: str, node, sku: SKU, capacity: int, pick: float, put: float) -> tuple[Buffer, Buffer]:
    """A site on `node`: a source buffer kept full of `sku` and a sink buffer, both placed off the floor's obstacles."""
    source = Buffer(env=env, name=name, node=node, capacity=capacity, source=[sku], pick_time=pick)
    sink = Buffer(env=env, name=f"{name}-In", node=node, capacity=capacity, sink=True, put_time=put)
    for buffer in (source, sink):
        env.layout.place(buffer, obstacle=False)
    return source, sink


def transfer(coordinator: Coordinator, sku: SKU, origin: Buffer, destination: Buffer) -> bool:
    """A request of a pallet of `origin` to `destination`; False when every pallet of `origin` is already requested."""
    pallet = origin.available(sku)
    if pallet is None:
        return False
    coordinator.request(pallet, destination)
    return True


def fleet100(path: Path, until: float, seed: int) -> None:
    """100 vehicles on a 20 x 20 lattice, under reservation control."""
    side, vehicles, houses = 20, 100, 12
    with Environment(seed=seed) as env:
        recorder = TraceRecorder(env, path)
        layout = env.layout
        layout.set_grid(Grid(5, 5))
        layout.set_network(Lattice((0, 0, 5 * (side - 1), 5 * (side - 1)), neighbors=4, capacity=2))
        rnd = random.Random(seed)
        crate = SKU("crate", weight=10.0, volume=0.2)
        cells = [(i, j) for i in range(1, side - 1) for j in range(1, side - 1)]
        spots = rnd.sample(cells, houses)
        sites = [
            site(env, f"WH-{k:02d}", lattice_node(env, i, j), crate, capacity=20, pick=6.0, put=4.0)
            for k, (i, j) in enumerate(spots)
        ]
        kind = AGVType(
            name="tugger",
            speed_profile=TrapezoidalProfile(
                max_speed=1.5, acceleration=0.5, deceleration=0.5, battery_degradation_fn=lambda level: 1.0
            ),
            battery_capacity=100_000.0,
            length=1.2,
            min_gap=0.3,
            load_time=3.0,
            unload_time=3.0,
        )
        starts = rnd.sample([(i, j) for i in range(side) for j in range(side)], vehicles)
        agvs = [
            AGV(env=env, agv_type=kind, agv_id=f"AGV-{k:03d}", initial_node=lattice_node(env, i, j))
            for k, (i, j) in enumerate(starts)
        ]
        fleet = Fleet(
            env=env,
            graph=layout.graph(),
            vehicles=agvs,
            traffic_controller=ReservationController(env=env, graph=layout.graph()),
            name="fleet",
        )
        coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))

        def orders() -> Generator:
            while True:
                (origin, _), (_, destination) = rnd.sample(sites, 2)
                transfer(coordinator, crate, origin, destination)
                yield env.timeout(rnd.expovariate(1 / 2.0))

        env.process(orders())
        env.run(until=until)
        recorder.close()


def lanes1000(path: Path, until: float, seed: int) -> None:
    """1,000 vehicles on 50 parallel lanes, default traffic control, transfers between the two ends of every lane."""
    lanes, per_lane, length = 50, 20, 100.0
    with Environment(seed=seed) as env:
        recorder = TraceRecorder(env, path)
        layout = env.layout
        layout.set_network(
            Lanes(
                {
                    f"lane-{n:02d}": {
                        "vertices": [
                            {"id": "a", "position": [0, 2 * n, 0]},
                            {"id": "b", "position": [length, 2 * n, 0]},
                        ]
                    }
                    for n in range(lanes)
                }
            )
        )

        def end(n: int, vertex: str):
            return layout.node_at(Address({"kind": "lane_vertex", "lane": f"lane-{n:02d}", "vertex": vertex}))

        crate = SKU("crate", weight=1.0, volume=0.01)
        kind = AGVType(
            name="shuttle",
            speed_profile=TrapezoidalProfile(
                max_speed=10.0, acceleration=2.0, deceleration=2.0, battery_degradation_fn=lambda level: 1.0
            ),
            battery_capacity=1_000_000.0,
            length=0.8,
            min_gap=0.2,
            load_time=1.0,
            unload_time=1.0,
        )
        fleets: list[Fleet] = []
        ends: list[tuple[tuple[Buffer, Buffer], tuple[Buffer, Buffer]]] = []
        for n in range(lanes):
            west, east = (
                site(env, f"WH-{n:02d}-{side}", end(n, vertex), crate, capacity=per_lane, pick=0.5, put=0.5)
                for side, vertex in (("W", "a"), ("E", "b"))
            )
            ends.append((west, east))
            agvs = [
                AGV(
                    env=env,
                    agv_type=kind,
                    agv_id=f"AGV-{n:02d}-{k:02d}",
                    initial_node=end(n, "a" if k % 2 == 0 else "b"),
                )
                for k in range(per_lane)
            ]
            fleets.append(Fleet(env=env, graph=layout.graph(), vehicles=agvs, name=f"lane{n:02d}"))
        coordinator = Coordinator(env=env, fleets=fleets, controller=Controller(dispatch=NearestIdle()))

        def orders(west: tuple[Buffer, Buffer], east: tuple[Buffer, Buffer]) -> Generator:
            flip = False
            while True:
                (origin, _), (_, destination) = (east, west) if flip else (west, east)
                transfer(coordinator, crate, origin, destination)
                flip = not flip
                yield env.timeout(1.0)

        for west, east in ends:
            env.process(orders(west, east))
        env.run(until=until)
        recorder.close()


# --- plant100 -------------------------------------------------------------------------------------------------------

PLANT_TOP = 70.0
"""The y of the north road; the south road runs at y = 0."""
RACK_AISLES = (6.0, 12.0, 18.0, 24.0)
"""The x of the four rack aisles."""
RACK_PITCH = 1.25
"""The distance between consecutive aisle nodes of a rack: one vertical per bay."""
START_AISLE, END_AISLE, EAST_ROAD = 36.0, 57.0, 84.0
"""The x of the staging areas' start aisle, of their end aisle and of the east road back north."""
UPPER_ROAD, LOWER_ROAD = 76.0, -4.0
"""The y of the road west from the north road to the west road, and of the road west from the start aisle to the south
road."""
DOCK_ROAD, EAST_TOP = -4.0, 74.0
"""The y of the road past the docks and of the road from the east road back to the end aisle."""
STAND_YS = (8.0, 14.0, 20.0, 26.0, 32.0, 38.0, 44.0, 50.0)
"""The y of the eight stands, on lay-bys west of the west road."""
STAGING_YS = (8.0, 24.0, 40.0, 56.0)
"""The y of row 0 of each staging area; its rows are 2 m apart."""
DOCK_XS = (60.0, 66.0, 72.0, 78.0)
"""The x of the road node at which the lay-by of each dock starts."""
STAGING_ROWS, STAGING_COLUMNS, TRUCK_CAPACITY = 3, 11, 33
REFILL = 30.0
"""A stand gets a new pallet this many seconds after each pick-up."""
RACK_FILL = 0.6
"""The share of the rack slots holding a pallet at the start."""


def plant_network() -> tuple[LayoutGraph, dict[str, dict[str, object]], dict[str, str]]:
    """The plant's graph, the lane zone of each staging row, and the node ids by role.

    Every road is one-way. Fleets A and B share one network: a south road east (y = 0) to the entries of the four rack
    aisles, which run north to a north road east (y = 70); from it an upper road west (y = 76) to a west road south
    (x = 0), back to the south road; and the staging areas' start aisle south (x = 36) from the north road's east end to
    a lower road west (y = -4), back to the south road. So fleet A never enters the start aisle and fleet B never takes
    the west road. Fleet C has its own: the end aisle south (x = 57) to a road east past the four docks, an east road
    north and a road west back to the end aisle. The stands, the docks, and each fleet's parking area and charging
    station are on lay-bys; fleet A's parking area is north of the upper road and fleet B's south of the lower road, so
    that the map's row of parked vehicles covers no rack, staging area or dock. The staging rows are the only two-way
    pieces, each a lane of capacity 1 with hold-back over its access nodes and positions."""
    nodes: dict[str, Node] = {}
    arcs: list[Arc] = []
    roles: dict[str, str] = {}

    def node(name: str, x: float, y: float) -> str:
        if name not in nodes:
            nodes[name] = Node(name, x, y)
        return name

    def road(*names: str) -> None:
        for a, b in zip(names, names[1:]):
            arcs.append(Arc(nodes[a], nodes[b], bidirectional=False))

    def lay_by(a: str, name: str, x: float, y: float, b: str) -> str:
        """A node off the road between the road nodes `a` and `b`, entered from `a` and left to `b`."""
        node(name, x, y)
        road(a, name, b)
        return name

    # The south road east to the last aisle, the four rack aisles north, the north road east to the start aisle.
    south = [node(f"S{x:g}", x, 0.0) for x in range(0, int(RACK_AISLES[-1]) + 1, 3)]
    north = [node(f"N{x:g}", x, PLANT_TOP) for x in range(int(RACK_AISLES[0]), int(START_AISLE) + 1, 3)]
    road(*south)
    road(*north)
    for rack, x in enumerate(RACK_AISLES):
        aisle = [node(f"R{rack}-{v:02d}", x, 4.0 + RACK_PITCH * v) for v in range(50)]
        road(f"S{x:g}", *aisle, f"N{x:g}")
    # From the north road at x = 30, the upper road west, with fleet A's parking area on a lay-by north of it, then the
    # west road south with a lay-by for fleet A's charging station and for each stand, back to the south road.
    upper = [node(f"U{x:g}", x, UPPER_ROAD) for x in range(30, -1, -3)]
    road("N30", *upper)
    roles["PA"] = lay_by("U15", "PA-bay", 13.5, UPPER_ROAD + 6.0, "U12")
    west: list[str] = []
    stands = sorted(((f"L{k}", y) for k, y in enumerate(STAND_YS)), key=lambda item: -item[1])
    for name, y in [("CA", 64.0), *stands]:
        a, b = node(f"W{y + 1.5:g}", 0.0, y + 1.5), node(f"W{y - 1.5:g}", 0.0, y - 1.5)
        west += [a, b]
        roles[name] = lay_by(a, f"{name}-bay", -1.5, y, b)
    road(upper[-1], *west, "S0")
    # The start aisle south from the north road, a node every 2 m, then the lower road west back to the south road,
    # with fleet B's parking area and charging station on lay-bys.
    start = [node(f"SA{y}", START_AISLE, y) for y in range(int(PLANT_TOP) - 2, -1, -2)]
    lower = [node(f"B{x}", x, LOWER_ROAD) for x in range(int(START_AISLE), -1, -3)]
    road(f"N{START_AISLE:g}", *start, *lower, "S0")
    roles["CB"] = lay_by("B27", "CB-bay", 25.5, LOWER_ROAD - 1.5, "B24")
    roles["PB"] = lay_by("B3", "PB-bay", -6.0, LOWER_ROAD - 6.0, "B0")
    # The end aisle south, a node every 2 m; the staging rows between the two aisles.
    end = [node(f"EA{y:g}", END_AISLE, y) for y in range(int(EAST_TOP), int(DOCK_ROAD) - 1, -2)]
    road(*end)
    zones: dict[str, dict[str, object]] = {}
    for area, y0 in enumerate(STAGING_YS):
        for row in range(STAGING_ROWS):
            y = y0 + 2.0 * row
            chain = [node(f"G{area}{row}-in", START_AISLE + 1.5, y)]
            chain += [node(f"G{area}{row}-{c:02d}", START_AISLE + 3.0 + 1.5 * c, y) for c in range(STAGING_COLUMNS)]
            chain.append(node(f"G{area}{row}-out", END_AISLE - 1.5, y))
            for a, b in zip([f"SA{y:g}", *chain], [*chain, f"EA{y:g}"]):
                arcs.append(Arc(nodes[a], nodes[b], bidirectional=True))
            zones[f"lane:{area}:{row}"] = {
                "members": [*chain, *zip(chain, chain[1:])],
                "capacity": 1,
                "hold_back": True,
            }
    # The dock road east, a node every 3 m, a lay-by for each dock; the east road north; the road west to the end aisle.
    dock_road = [node(f"D{x:g}", x, DOCK_ROAD) for x in range(int(END_AISLE) + 3, int(EAST_ROAD) + 1, 3)]
    road(end[-1], *dock_road)
    for k, x in enumerate(DOCK_XS):
        roles[f"D{k}"] = lay_by(f"D{x:g}", f"D{k}-bay", x + 1.5, DOCK_ROAD - 1.5, f"D{x + 3:g}")
    east = [node(f"E{y:g}", EAST_ROAD, y) for y in range(int(DOCK_ROAD) + 3, int(EAST_TOP) + 1, 3)]
    road(dock_road[-1], *east)
    roles["CC"] = lay_by("E26", "CC-bay", EAST_ROAD + 1.5, 27.5, "E29")
    roles["PC"] = lay_by("E38", "PC-bay", EAST_ROAD + 1.5, 39.5, "E41")
    top = [node(f"T{x:g}", x, EAST_TOP) for x in range(int(EAST_ROAD) - 3, int(END_AISLE), -3)]
    road(east[-1], *top, end[0])
    return LayoutGraph(nodes.values(), arcs), zones, roles


class LineOutput(Stand):
    """A stand that a line refills: a process puts a new pallet of `sku` on it `REFILL` seconds after each pick-up."""

    sku: SKU

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        super().picked_up(position, pallet)
        self.env.process(self._refill())

    def _refill(self) -> Generator:
        yield self.env.timeout(REFILL)
        create_pallet(self.position, self.sku)


class RandomDispatch:
    """The dispatch slot of the plant: each idle vehicle gets a mission from a random occupied position its fleet
    serves to a random free position, both drawn with the stream ``bench/dispatch``.

    `work` gives, for each fleet, the holders it picks up from and those it drops off at (a function, since trucks come
    and go). The origin is a pallet that no mission takes yet and whose holder lets the fleet's type pick it up; the
    destination is a free position whose holder lets the type drop off there (``check_reachable``: ``no_lift``,
    ``lane_blocked``, ``lane_conflict``), so that ``Fleet.assign`` refuses neither. The vehicles of a fleet share one
    type, so the first idle vehicle answers for all; the vehicle is the first idle one, in id order, with a route to
    the pallet and from it to the destination."""

    listens: frozenset[StrEnum] = frozenset(
        {
            Trigger.VEHICLE_IDLE,
            Trigger.PALLET_CREATED,
            Trigger.POSITION_FILLED,
            Trigger.POSITION_FREED,
            Trigger.TRUCK_ARRIVED,
        }
    )

    def __init__(
        self,
        env: Environment,
        work: list[tuple[Fleet, Callable[[], Sequence[Holder]], Callable[[], Sequence[Holder]]]],
    ) -> None:
        self.rng = env.rng("bench/dispatch")
        self.work = work

    def decide(self, view: View) -> Assign | None:
        for fleet, origins, destinations in self.work:
            vehicles = view.idle_vehicles(fleet)
            if not vehicles:
                continue
            probe = vehicles[0]
            pallets = [
                pallet
                for holder in origins()
                for pallet in view.pallets(holder=holder, available=True)
                if holder.check_reachable(pallet.holder, probe, "pick_up") is None
            ]
            if not pallets:
                continue
            free = [
                position
                for holder in destinations()
                for position in view.free_positions(holder)
                if holder.check_reachable(position, probe, "drop_off") is None
            ]
            if not free:
                continue
            pallet, destination = self.rng.choice(pallets), self.rng.choice(free)
            origin = pallet.holder
            weight = float(pallet.sku.weight)
            for agv in vehicles:
                if math.isfinite(view.route_cost(agv, view.node(agv), origin)) and math.isfinite(
                    view.route_cost(agv, origin, destination, load_weight=weight, loaded=True)
                ):
                    return Assign(pallet, destination, agv)
        return None


class Concluded(MissionRules):
    """Counts the missions its fleet concludes; with `docks`, a full truck makes its dock's yard depart it."""

    def __init__(self, yards: dict[Dock, Yard] | None = None) -> None:
        self.count = 0
        self.yards = yards or {}

    def concluded(self, mission: Mission) -> None:
        self.count += 1
        truck = mission.destination.holder
        if isinstance(truck, Truck) and len(truck.pallets()) == truck.capacity:
            self.yards[truck.dock].full(truck)


class Yard:
    """The trucks of one dock: one arrives at the start, and the next when the previous one has departed full."""

    def __init__(self, env: Environment, dock: Dock) -> None:
        self.env, self.dock = env, dock
        self.departed = 0
        self._full = env.event()

    def trucks(self) -> Generator:
        while True:
            Truck(env=self.env, dock=self.dock, capacity=TRUCK_CAPACITY)
            self._full = self.env.event()
            yield self._full
            truck = self.dock.truck
            assert truck is not None
            truck.depart()  # after the last drop-off's service: no vehicle inside and no position reserved
            self.departed += 1

    def full(self, truck: Truck) -> None:
        if truck is self.dock.truck and not self._full.triggered:
            self._full.succeed()


def plant100(path: Path, until: float, seed: int) -> None:
    """100 vehicles in three fleets, four racks of 500 slots, eight stands, four staging areas and four docks."""
    with Environment(seed=seed) as env:
        recorder = TraceRecorder(env, path)
        graph, zones, roles = plant_network()
        layout = env.layout
        layout.set_network(Explicit(graph, zones=zones))
        ref = layout.node
        case = SKU("case", weight=200.0, volume=1.0)

        stands = []
        for k in range(len(STAND_YS)):
            stand = LineOutput(env=env, name=f"Line {k + 1}", node=ref(roles[f"L{k}"]))
            stand.sku = case
            stands.append(stand)
        racks = [
            Rack(
                env=env,
                name=f"Rack {k + 1}",
                aisle=[ref(f"R{k}-{v:02d}") for v in range(50)],
                levels=(0.0, 1.2, 2.4, 3.6, 4.8),
                sides=("left", "right"),
                places_per_span=2,
                bay_width=RACK_PITCH,
                depth=1.2,
                aisle_width=3.0,
            )
            for k in range(len(RACK_AISLES))
        ]
        slots = sum(rack.capacity for rack in racks)
        assert slots == 2000, slots
        areas = [
            StagingArea(
                env=env,
                name=f"Staging {k + 1}",
                rows=[[ref(f"G{k}{r}-{c:02d}") for c in range(STAGING_COLUMNS)] for r in range(STAGING_ROWS)],
                access=[(ref(f"G{k}{r}-in"), ref(f"G{k}{r}-out")) for r in range(STAGING_ROWS)],
                drop_off="start",
                pick_up="end",
                pitch=(1.5, 2.0),
                margin=(0.25, 0.25),
            )
            for k in range(len(STAGING_YS))
        ]
        docks = [Dock(env=env, name=f"Dock {k + 1}", node=ref(roles[f"D{k}"])) for k in range(len(DOCK_XS))]
        yards = {dock: Yard(env, dock) for dock in docks}

        def vehicle_type(name: str, lift: LiftSpeeds | None) -> AGVType:
            return AGVType(
                name=name,
                speed_profile=TrapezoidalProfile(
                    max_speed=1.5, acceleration=0.5, deceleration=0.5, battery_degradation_fn=lambda level: 1.0
                ),
                battery_capacity=None,
                load_time=5.0,
                unload_time=5.0,
                length=1.0,
                width=0.8,
                min_gap=0.2,
                lift=lift,
            )

        forklift = vehicle_type(
            "forklift", LiftSpeeds(up_loaded=0.4, up_unloaded=0.6, down_loaded=0.5, down_unloaded=0.7)
        )
        loader = vehicle_type("loader", None)  # the staging areas and the trucks are on the floor
        traffic = ReservationController(env=env, graph=layout.graph(), policy=StandardTrafficPolicy())
        fleets: dict[str, Fleet] = {}
        counts: dict[str, Concluded] = {}
        for name, kind, size in (("A", forklift, 40), ("B", forklift, 40), ("C", loader, 20)):
            parking = ParkingArea(env=env, name=f"Parking {name}", node=ref(roles[f"P{name}"]), capacity=size)
            charger = ChargingStation(env=env, name=f"Charger {name}", node=ref(roles[f"C{name}"]), n_slots=2)
            vehicles = [
                AGV(env=env, agv_type=kind, agv_id=f"{name}-{i:02d}", initial_node=ref(roles[f"P{name}"]))
                for i in range(1, size + 1)
            ]
            for agv in vehicles:
                parking.arrive(agv)
            counts[name] = Concluded(yards if name == "C" else None)
            fleets[name] = Fleet(
                env=env,
                graph=layout.graph(),
                vehicles=vehicles,
                parking_areas=[parking],
                charging_stations=[charger],
                traffic_controller=traffic,
                rules=counts[name],
                name=name,
            )
        assert sum(len(fleet.vehicles) for fleet in fleets.values()) == 100

        def trucks() -> list[Holder]:
            return [dock.truck for dock in docks if dock.truck is not None]

        dispatch = RandomDispatch(
            env,
            [
                (fleets["A"], lambda: stands, lambda: racks),
                (fleets["B"], lambda: racks, lambda: areas),
                (fleets["C"], lambda: areas, trucks),
            ],
        )
        Coordinator(
            env=env, fleets=list(fleets.values()), controller=Controller(dispatch=dispatch, rest=NearestParking())
        )

        for stand in stands:
            create_pallet(stand.position, case)
        positions = [position for rack in racks for position in rack.positions]
        for position in env.rng("bench/fill").sample(positions, round(RACK_FILL * slots)):
            create_pallet(position, case)
        for yard in yards.values():
            env.process(yard.trucks())
        try:
            env.run(until=until)
            outcome = f"ran to the horizon, {until:g} s"
        except RunFailure as error:
            outcome = f"RunFailure {error.kind} at t = {error.diagnosis.time:.1f} s: {error.message}"
            recorder.close()
            print(f"plant100 seed {seed}: {outcome}")
            raise SystemExit(f"plant100: the run failed with {error.kind}") from None
        recorder.close()
        stored = sum(len(rack.pallets()) for rack in racks)
        staged = sum(len(area.pallets()) for area in areas)
        print(f"plant100 seed {seed}: {outcome}")
        print(
            f"  {len(graph.nodes)} nodes, {slots} rack slots, {sum(len(f.vehicles) for f in fleets.values())} vehicles"
        )
        print(f"  missions concluded: A {counts['A'].count}, B {counts['B'].count}, C {counts['C'].count}")
        print(f"  trucks departed: {sum(yard.departed for yard in yards.values())}")
        print(f"  at the end: rack {stored} / {slots}, staging {staged} / {sum(a.capacity for a in areas)}")


WORKLOADS = {
    "fleet100": (fleet100, 300.0, 100),
    "lanes1000": (lanes1000, 120.0, 312),
    "plant100": (plant100, 1800.0, 0),
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workload", choices=sorted(WORKLOADS), required=True)
    parser.add_argument("--until", type=float, help="simulated seconds")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    build, until, seed = WORKLOADS[args.workload]
    output = args.output or OUTPUT / f"{args.workload}.simtrace"
    output.parent.mkdir(parents=True, exist_ok=True)
    build(output, until if args.until is None else args.until, seed if args.seed is None else args.seed)
    trace = Trace.open(output)
    trace.check()
    assert trace.verify()
    print(output, output.stat().st_size)
