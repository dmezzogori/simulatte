# Components: a stand, a rack, a staging area and a dock

A small warehouse with every holder of the package: a line puts pallets on a stand, one fleet stores them in a
rack, a second brings them to a staging area, and a third loads them into trucks at a dock. Read it to see the
holders working together and dispatch slots written for them.

You should know the holders, as after [Use the holders](../how-to/use-the-holders.md), and how to
[write a decision slot](../how-to/write-a-decision-slot.md).

![The map of the model: on the left a loop road around a rack of two bands with the stand above it, in the middle a staging area of three rows of four positions, on the right a loop road with a dock below it whose truck is partly loaded; parking areas and charging stations stand beside the roads, and six vehicles of three fleets are at work](../../assets/intralogistics/example-components.png)

<!-- The harness shot `components-fit` (node studio/harness/render.mjs): the fixture components of studio/fixtures/map, a frame of examples/intralogistics_components.py recorded with seed 19, at t = 1,340 s. -->

## The model

A pallet appears on the stand every 30 s while the stand is free. Fleet A takes it into a rack of 24 slots on
three levels. Fleet B takes it from the rack into a row of the staging area, entering from the row's start.
Fleet C takes it from the row's other end into the truck at the dock. A truck of six positions arrives every
600 s and leaves when it is full.

Every road is one-way, so no two vehicles meet head-on. The rows of the staging area are the only two-way
pieces, and each takes one vehicle at a time. The traffic controller is `ReservationController` with
`WaitOnly`, which resolves no deadlock, so the model must avoid them by itself.

## What to look at

- **The zones** declared with the network, one for each row of the staging area.
- **The dispatch slot of each fleet**, written from the view's queries. None sends a vehicle into a row that
  another vehicle uses, which is how the model avoids deadlocks.
- **`StagingArea.reachable`** and **`view.route_cost`**, which the slots ask before they choose a position.
- **The lay-bys.** Each parking area, each charging station and the dock stand beside their road, so a vehicle
  that rests, charges or loads blocks nobody.
- **Three fleets under one coordinator.** The forklifts of A and B have a `lift`; the loaders of C serve the
  floor only.
- **The trucks**, made by a process during the run, which leave with `truck.depart()` when full.

## The output

```text
A stand, a rack, a staging area and a dock
Layout: 54 nodes; fleets: A, B, C of 2 vehicles each; horizon 3600 s
Pallets created: 61
Pallets stored:  60
Pallets staged:  36
Pallets loaded:  30
Trucks departed: 5
Failures:        none

Rack:    24 of 24 slots occupied
Staging: 6 of 12 positions occupied
Dock:    empty
```

The counts agree. Of 61 pallets created, 60 were stored and one is on the stand. Of the 60 stored, 36 were
staged and 24 fill the rack. Of the 36 staged, 30 left in five trucks and six are in the staging area. No run
failure, and no vehicle ever waited for a row.

## The script

```bash
uv run python examples/intralogistics_components.py
```

```python { .run }
r"""A stand, a multi-level rack, a staging area and a dock with trucks, served by three fleets.

A production line puts a pallet on the stand every 30 s while the stand is free. Fleet A takes it into the rack, fleet
B takes it from the rack into a row of the staging area, entering from the start side, and fleet C takes it from the
end side of the area into the truck at the dock. A truck of 6 positions arrives every 600 s (later when the dock still
holds the previous one) and departs when it is full. Every road is one-way, so no two vehicles ever meet head-on; the
rows of the staging area are the only two-way pieces, and each takes one vehicle at a time: a zone of capacity 1 with
hold-back over the row's positions and its two access nodes::

    AT ---------> WT <------------------ ST           ET <--------------- ERT
    ^             |                      ^            |                   ^
    AU            R0  rack aisle,        SJ2 =row 2= EJ2                  |
    ^             R1  southward          SJ1 =row 1= EJ1                  E2 <- PC (parking C)
    AS (stand)    R2                     SJ0 =row 0= EJ0                  ^
    ^  <- PA      R3                     ^            |                   E1 <- CC (charging C)
    AM (parking A)|                      SB           EB -> DI ---------> DO
    ^  <- CA      v                      ^                   \-> DK --/
    AB <--------- WB -> B1 -> B2 -> B3 --+                       (dock)
    (charging A)         CB    PB
                    (charging B, parking B)

Each parking area and charging station stands on a lay-by beside its road (``PA`` is entered from ``AM`` and left to
``AS``), so a vehicle resting or charging there blocks nobody. The traffic controller is ``ReservationController``
with ``WaitOnly``: no deadlock is broken, so the controller of this example avoids them. Its dispatch has one slot per
fleet, each written here from the view's queries and the area's ``reachable``; like the plant's reference policies it
never sends a vehicle into a row that another vehicle holds: a row with a reserved position, a pallet promised to a
mission, or a vehicle on its nodes. Charging (``ThresholdThenFull``) and rest (``NearestParking``) are the stock
slots. The run stops after one hour.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from enum import StrEnum

from simpy.events import ProcessGenerator

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    ChargingStation,
    Controller,
    Coordinator,
    Decision,
    Dock,
    Fleet,
    Holder,
    LayoutGraph,
    LiftSpeeds,
    Mission,
    MissionRules,
    NearestParking,
    Node,
    Pallet,
    ParkingArea,
    Position,
    PositionState,
    Rack,
    ReservationController,
    SKU,
    StagingArea,
    Stand,
    ThresholdThenFull,
    TrapezoidalProfile,
    Trigger,
    Truck,
    View,
    Wait,
    WaitOnly,
    create_pallet,
)
from simulatte.layout import Explicit

HORIZON = 3600.0
"""Seconds simulated."""
STAND_EVERY = 30.0
"""The line puts a pallet on the stand at every multiple of this many seconds at which the stand is free."""
TRUCK_EVERY = 600.0
"""A truck arrives at every multiple of this many seconds, or when the previous one departs if that is later."""
TRUCK_CAPACITY = 6
RETRY = 5.0
"""When a fleet has work but every row it could use is held, its slot asks again this many seconds later: a vehicle
leaving a row raises no trigger."""

ROWS, COLUMNS = 3, 4
LISTENS: frozenset[StrEnum] = frozenset(
    {
        Trigger.PALLET_CREATED,
        Trigger.POSITION_FILLED,
        Trigger.POSITION_FREED,
        Trigger.VEHICLE_IDLE,
        Trigger.TRUCK_ARRIVED,
    }
)


# --- The network ----------------------------------------------------------------------------------------------------


def network() -> tuple[LayoutGraph, dict[str, dict[str, object]]]:
    """The graph drawn in the module's docstring and the lane zone of each row of the staging area."""
    nodes: dict[str, Node] = {}
    arcs: list[Arc] = []

    def node(name: str, x: float, y: float) -> None:
        nodes[name] = Node(name, x, y)

    def road(*names: str) -> None:
        """One-way arcs along `names`."""
        for a, b in zip(names, names[1:]):
            arcs.append(Arc(nodes[a], nodes[b], bidirectional=False))

    def two_way(a: str, b: str) -> None:
        arcs.append(Arc(nodes[a], nodes[b], bidirectional=True))

    # The staging area: row r at y = 4 + 2r; its start access node, four positions and end access node 1.5 m apart.
    zones: dict[str, dict[str, object]] = {}
    for row in range(ROWS):
        y = 4.0 + 2.0 * row
        node(f"SJ{row}", 0.0, y)
        node(f"EJ{row}", 10.5, y)
        chain = [f"SA{row}", *(f"P{row}{column}" for column in range(COLUMNS)), f"EA{row}"]
        for index, name in enumerate(chain):
            node(name, 1.5 * (index + 1), y)
        for a, b in zip([f"SJ{row}", *chain], [*chain, f"EJ{row}"]):
            two_way(a, b)
        zones[f"row:{row}"] = {"members": [*chain, *zip(chain, chain[1:])], "capacity": 1, "hold_back": True}
    # West: the start aisle north, the rack's aisle south, fleet A's road north with the stand, fleet B's road east.
    for name, x, y in (
        ("SB", 0.0, 2.0),
        ("ST", 0.0, 10.0),
        ("WT", -4.0, 10.0),
        ("R0", -4.0, 8.0),
        ("R1", -4.0, 6.75),
        ("R2", -4.0, 5.5),
        ("R3", -4.0, 4.25),
        ("WB", -4.0, 2.0),
        ("AB", -8.5, 2.0),
        ("CA", -10.0, 3.0),
        ("AM", -8.5, 4.0),
        ("PA", -10.0, 5.0),
        ("AS", -8.5, 6.0),
        ("AU", -8.5, 8.0),
        ("AT", -8.5, 10.0),
        ("B1", -4.0, 0.0),
        ("CB", -3.0, -1.5),
        ("B2", -2.0, 0.0),
        ("PB", -1.0, -1.5),
        ("B3", 0.0, 0.0),
    ):
        node(name, x, y)
    road("SB", "SJ0", "SJ1", "SJ2", "ST", "WT", "R0", "R1", "R2", "R3", "WB")
    road("WB", "AB", "AM", "AS", "AU", "AT", "WT")
    road("AB", "CA", "AM")  # the lay-by of fleet A's charging station
    road("AM", "PA", "AS")  # the lay-by of fleet A's parking area
    road("WB", "B1", "B2", "B3", "SB")
    road("B1", "CB", "B2")  # the lay-by of fleet B's charging station
    road("B2", "PB", "B3")  # the lay-by of fleet B's parking area
    # East: the end aisle south, the dock on its lay-by, fleet C's road north.
    for name, x, y in (
        ("ET", 10.5, 10.0),
        ("EB", 10.5, 2.0),
        ("DI", 12.0, 2.0),
        ("DK", 13.5, 0.5),
        ("DO", 15.0, 2.0),
        ("CC", 16.5, 3.0),
        ("E1", 15.0, 4.0),
        ("PC", 16.5, 5.0),
        ("E2", 15.0, 6.0),
        ("ERT", 15.0, 10.0),
    ):
        node(name, x, y)
    road("ET", "EJ2", "EJ1", "EJ0", "EB", "DI", "DO", "E1", "E2", "ERT", "ET")
    road("DI", "DK", "DO")  # the lay-by of the dock
    road("DO", "CC", "E1")  # the lay-by of fleet C's charging station
    road("E1", "PC", "E2")  # the lay-by of fleet C's parking area
    return LayoutGraph(nodes.values(), arcs), zones


# --- The controller -------------------------------------------------------------------------------------------------


class FleetDispatch:
    """The dispatch slot of one fleet: its nearest idle vehicle takes the first pallet it can move, as `pick` orders
    them, to the position `place` gives for that vehicle; ``Wait`` while it has work and every row it could use is
    held (`waits`).

    The state it reads comes from the view's queries and the area's ``reachable``. Outside the view, the functions this
    example passes it also read ``dock.truck`` (the view has no query for the truck at a dock) and the staging area's
    structure, which does not change during a run: ``address``, ``positions``, ``rows``, ``lane(row).nodes`` and the
    ``drop_off`` and ``pick_up`` sides."""

    listens = LISTENS

    def __init__(
        self,
        name: str,
        fleet: Fleet,
        pick: Callable[[View], Iterator[Pallet]],
        place: Callable[[View, AGV], Position | None],
        waits: Callable[[View], bool] = lambda view: False,
    ) -> None:
        self.name = name
        self.fleet = fleet
        self.pick = pick
        self.place = place
        self.waits = waits

    def decide(self, view: View) -> Assign | Wait | None:
        vehicles = view.idle_vehicles(self.fleet)
        if not vehicles:
            return None
        for pallet in self.pick(view):
            origin = pallet.holder
            assert isinstance(origin, Position)
            best: tuple[float, str, AGV, Position] | None = None
            for agv in vehicles:
                destination = self.place(view, agv)
                if destination is None:
                    continue
                cost = view.route_cost(agv, view.node(agv), origin)
                weight = float(pallet.sku.weight)
                if not math.isfinite(cost) or not math.isfinite(
                    view.route_cost(agv, origin, destination, load_weight=weight, loaded=True)
                ):
                    continue
                if best is None or (cost, agv.id) < best[:2]:
                    best = (cost, agv.id, agv, destination)
            if best is not None:
                return Assign(pallet, best[3], best[2])
        return Wait(view.now + RETRY) if self.waits(view) else None


class Rows:
    """The rows of the staging area, read through the view: which are held, where to drop off and what to pick up."""

    def __init__(self, area: StagingArea) -> None:
        self.area = area

    def held(self, view: View) -> set[int]:
        """The rows with a reserved position, a pallet promised to a mission, or a vehicle on their nodes."""
        area = self.area
        untouched = set(view.free_positions(area)) | {
            pallet.holder for pallet in view.pallets(holder=area, available=True)
        }
        held = {area.address(position)[0] for position in area.positions if position not in untouched}
        nodes = {node: row for row in range(area.rows) for node in area.lane(row).nodes}
        for fleet in view.fleets():
            for agv in fleet.vehicles:
                row = nodes.get(view.node(agv))
                if row is not None:
                    held.add(row)
        return held

    def drop_off(self, view: View) -> Position | None:
        """The deepest free position, reachable from the drop-off side, of a row nobody holds; the lowest row first.

        This order is a heuristic of the example, which spreads the pallets over the rows; it is not a column sequence
        of the plant."""
        area, held = self.area, self.held(view)
        best: tuple[int, int, Position] | None = None
        for position in view.free_positions(area):
            row, column = area.address(position)
            if row in held or not area.reachable(position, area.drop_off):
                continue
            if best is None or (-column, row) < best[:2]:
                best = (-column, row, position)
        return None if best is None else best[2]

    def pick_up(self, view: View) -> Iterator[Pallet]:
        """The pallets reachable from the pick-up side in the rows nobody holds, oldest first."""
        area, held = self.area, self.held(view)
        for pallet in view.pallets(available=True):
            position = pallet.holder
            if not isinstance(position, Position) or position.holder is not area:
                continue
            if area.address(position)[0] not in held and area.reachable(position, area.pick_up):
                yield pallet

    def blocked(self, view: View, *, pallets: Callable[[], bool]) -> bool:
        """Whether some row is held while the fleet has pallets to move: freed, it may be usable."""
        return bool(self.held(view)) and pallets()


def available(view: View, holder: Holder) -> Iterator[Pallet]:
    """The pallets of `holder` that no mission takes yet, oldest first."""
    for pallet in view.pallets(available=True):
        position = pallet.holder
        if isinstance(position, Position) and position.holder is holder:
            yield pallet


class PerFleet(Controller):
    """The stock charging slot, one dispatch slot per fleet in the order given, the stock rest slot."""

    def __init__(self, *, charging: ThresholdThenFull, dispatch: list[FleetDispatch], rest: NearestParking) -> None:
        super().__init__(charging=charging, rest=rest)
        self.slots = dispatch

    def listens(self) -> frozenset[StrEnum]:
        return frozenset(super().listens() | LISTENS)

    def decide(self, view: View) -> Iterator[Decision | Wait]:
        raised = view.raised()
        named = [("charging", self.charging), *((slot.name, slot) for slot in self.slots), ("rest", self.rest)]
        for name, slot in named:
            if slot is None:
                continue
            # the rule of the stock controller (``control._listening``): a slot is asked for a trigger it listens to,
            # compared by identity, or for a TIMER whose subject is its name (its own Wait)
            if not any(
                (trigger is Trigger.TIMER and subject == name) or any(trigger is member for member in slot.listens)
                for trigger, subject in raised
            ):
                continue
            self.asking = name
            while (answer := slot.decide(view)) is not None:
                yield answer
                if isinstance(answer, Wait):
                    break


# --- Counting and the trucks ----------------------------------------------------------------------------------------


class Concluded(MissionRules):
    """Counts the missions its fleet concludes, and tells `then` of each."""

    def __init__(self, then: Callable[[Mission], None] | None = None) -> None:
        self.count = 0
        self.then = then

    def concluded(self, mission: Mission) -> None:
        self.count += 1
        if self.then is not None:
            self.then(mission)


class Yard:
    """Trucks of `capacity` positions arrive at `dock` every `every` seconds and depart when full."""

    def __init__(self, env: Environment, dock: Dock, *, capacity: int, every: float) -> None:
        self.env, self.dock, self.capacity, self.every = env, dock, capacity, every
        self.departed = 0
        self._full = env.event()

    def trucks(self) -> ProcessGenerator:
        env = self.env
        arrival = 0.0
        while True:
            arrival += self.every
            yield env.timeout(max(0.0, arrival - env.now))
            Truck(env=env, dock=self.dock, capacity=self.capacity)
            self._full = env.event()
            yield self._full
            truck = self.dock.truck
            assert truck is not None
            truck.depart()
            self.departed += 1

    def loaded(self, mission: Mission) -> None:
        """Called as each mission of the loading fleet concludes: the truck is full when it holds `capacity` pallets."""
        truck = mission.destination.holder
        if isinstance(truck, Truck) and len(truck.pallets()) == truck.capacity and not self._full.triggered:
            self._full.succeed()


def line(env: Environment, stand: Stand, sku: SKU, created: list[Pallet]) -> ProcessGenerator:
    """A pallet on the stand at every multiple of `STAND_EVERY` at which the stand is free."""
    while True:
        if stand.position.state is PositionState.FREE:
            created.append(create_pallet(stand.position, sku))
        yield env.timeout(STAND_EVERY)


# --- The model ------------------------------------------------------------------------------------------------------


def main() -> None:
    with Environment(seed=19) as env:
        graph, zones = network()
        layout = env.layout
        layout.set_network(Explicit(graph, zones=zones))
        ref = layout.node

        stand = Stand(env=env, name="Line output", node=ref("AS"))
        rack = Rack(
            env=env,
            name="Rack",
            aisle=[ref(name) for name in ("R0", "R1", "R2", "R3")],
            levels=(0.0, 1.5, 3.0),
            sides=("left", "right"),
            places_per_span=2,
            bay_width=1.25,
            depth=1.2,
            aisle_width=3.0,
        )
        area = StagingArea(
            env=env,
            name="Staging",
            rows=[[ref(f"P{row}{column}") for column in range(COLUMNS)] for row in range(ROWS)],
            access=[(ref(f"SA{row}"), ref(f"EA{row}")) for row in range(ROWS)],
            drop_off="start",
            pick_up="end",
            pitch=(1.5, 2.0),
            margin=(0.25, 0.25),
        )
        dock = Dock(env=env, name="Dock", node=ref("DK"))

        def vehicle_type(name: str, lift: LiftSpeeds | None) -> AGVType:
            return AGVType(
                name=name,
                speed_profile=TrapezoidalProfile(
                    max_speed=1.5, acceleration=0.5, deceleration=0.5, battery_degradation_fn=lambda level: 1.0
                ),
                battery_capacity=1000.0,  # one unit per metre travelled
                recharge_fn=lambda level, target: (target - level) / 5.0,  # five units per second
                load_time=5.0,
                unload_time=5.0,
                length=1.0,
                width=0.8,
                min_gap=0.2,
                lift=lift,
            )

        forklift = vehicle_type(
            "forklift", LiftSpeeds(up_loaded=0.25, up_unloaded=0.4, down_loaded=0.3, down_unloaded=0.5)
        )
        loader = vehicle_type("loader", None)  # it serves the floor only: the staging area and the truck

        traffic = ReservationController(env=env, graph=layout.graph(), policy=WaitOnly())
        yard = Yard(env, dock, capacity=TRUCK_CAPACITY, every=TRUCK_EVERY)
        fleets: dict[str, Fleet] = {}
        counts: dict[str, Concluded] = {}
        for name, kind, parking, charger in (
            ("A", forklift, "PA", "CA"),
            ("B", forklift, "PB", "CB"),
            ("C", loader, "PC", "CC"),
        ):
            vehicles = [AGV(env=env, agv_type=kind, agv_id=f"{name}-{i}", initial_node=ref(parking)) for i in (1, 2)]
            counts[name] = Concluded(yard.loaded if name == "C" else None)
            fleets[name] = Fleet(
                env=env,
                graph=layout.graph(),
                vehicles=vehicles,
                parking_areas=[ParkingArea(env=env, name=f"Parking {name}", node=ref(parking), capacity=2)],
                charging_stations=[ChargingStation(env=env, name=f"Charger {name}", node=ref(charger), n_slots=2)],
                traffic_controller=traffic,
                rules=counts[name],
                name=name,
            )

        # One dispatch slot per fleet: what it picks up, oldest first, and where the chosen vehicle drops it off.
        rows = Rows(area)

        def into_truck(view: View, agv: AGV) -> Position | None:
            truck = dock.truck
            return None if truck is None else view.first_free(truck, agv)

        def b_waits(view: View) -> bool:
            return rows.blocked(view, pallets=lambda: any(available(view, rack)))

        def c_waits(view: View) -> bool:
            return dock.truck is not None and rows.blocked(view, pallets=lambda: any(available(view, area)))

        dispatch = [
            FleetDispatch(
                "dispatch A",
                fleets["A"],
                pick=lambda view: available(view, stand),
                place=lambda view, agv: view.first_free(rack, agv),
            ),
            FleetDispatch(
                "dispatch B",
                fleets["B"],
                pick=lambda view: available(view, rack),
                place=lambda view, agv: rows.drop_off(view),
                waits=b_waits,
            ),
            FleetDispatch("dispatch C", fleets["C"], pick=rows.pick_up, place=into_truck, waits=c_waits),
        ]
        Coordinator(
            env=env,
            fleets=list(fleets.values()),
            controller=PerFleet(charging=ThresholdThenFull(threshold=0.3), dispatch=dispatch, rest=NearestParking()),
        )

        sku = SKU("case", weight=200.0, volume=1.0)
        created: list[Pallet] = []
        env.process(line(env, stand, sku, created))
        env.process(yard.trucks())
        try:
            env.run(until=HORIZON)
            failure = "none"
        except RunFailure as error:
            failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s: {error.message}"

        truck = dock.truck
        print("A stand, a rack, a staging area and a dock")
        print(f"Layout: {len(graph.nodes)} nodes; fleets: A, B, C of 2 vehicles each; horizon {HORIZON:.0f} s")
        print(f"Pallets created: {len(created)}")
        print(f"Pallets stored:  {counts['A'].count}")
        print(f"Pallets staged:  {counts['B'].count}")
        print(f"Pallets loaded:  {counts['C'].count}")
        print(f"Trucks departed: {yard.departed}")
        print(f"Failures:        {failure}")
        print()
        print(f"Rack:    {len(rack.pallets())} of {rack.capacity} slots occupied")
        print(f"Staging: {len(area.pallets())} of {area.capacity} positions occupied")
        print(f"Dock:    {'empty' if truck is None else f'{truck.id} with {len(truck.pallets())} of {truck.capacity}'}")


if __name__ == "__main__":
    main()
```
