# Intralogistics API Reference

Import everything from `simulatte.intralogistics`; the layout and its declarations (`Explicit`, `Lattice`, `Lanes`) come
from `simulatte.layout`.

Every environment has a layout, `env.layout`. A transport network is declared on it once, before activation, and
components take handles of it, never `Node` or `LayoutGraph` objects (a concrete one raises `LayoutError`, code
`foreign-handle`). Physical fields (`agv.current_node`, `fleet.graph`, `controller.graph`, bays, `station.node`,
`area.node`) raise `LayoutNotReady` until `env.layout.prepare()` or `env.activate()`; they hold canonical nodes, equal
to the declared ones and different objects (compare with `==`).

## Spatial Layer

### Declaring the network and handles

```python
layout = env.layout  # created on first read
layout.set_network(Explicit(graph, capacities={"N1": 2}, zones={"z": {"capacity": 1, "members": ["N1", ("N1", "N2")]}}))
# Lattice(...) and Lanes(...) are the other two declarations; a second call before preparation replaces the first.

layout.graph()  # GraphRef: Fleet(graph=), ReservationController(graph=)
layout.node("N1")  # NodeRef of an explicit node; layout.node_at(Address(...)) for generated networks
layout.port(entity, "out")  # PortRef of a named port
```

`Explicit(graph, *, clearance=0, blocked=None, capacity=None, capacities=None, block_length=None, zones=None)` keeps each
arc's direction, `speed_limit`, `passing` and `length`. Zone members are node ids or pairs of ids.

### Node

```python
@dataclass(frozen=True)
class Node:
    id: str
    x: float
    y: float
```

### Arc

```python
@dataclass(frozen=True)
class Arc:
    source: Node
    target: Node
    bidirectional: bool = True
    speed_limit: float | None = None  # positive and finite when given
    length: float | None = None  # travelled length; None: the chord; never shorter than the chord
    passing: bool = False  # opposite traffic may pass on this arc (ReservationController)
```

### LayoutGraph

```python
class LayoutGraph:
    def __init__(self, nodes: Iterable[Node], arcs: Iterable[Arc]) -> None: ...

    @property
    def nodes(self) -> tuple[Node, ...]: ...  # insertion order
    def neighbors(self, node: Node) -> list[Node]: ...
    def arc_between(self, source: Node, target: Node) -> Arc | None: ...
    def distance(self, source: Node, target: Node) -> float: ...  # chord, requires arc
    def length(self, source: Node, target: Node) -> float: ...  # travelled arc length, requires arc
    def path_length(self, path) -> float: ...  # sum of arc lengths
    @staticmethod
    def path_distance(path: list[Node]) -> float: ...  # sum of chords
    def shortest_path(self, source: Node, target: Node) -> list[Node] | None: ...  # Dijkstra by arc length
    def subdivide(self, max_length: float) -> LayoutGraph: ...  # split long arcs; new nodes "<a>~<b>#<k>"
```

### Routing

```python
@dataclass(frozen=True)
class RouteRequest:
    agv: AGV | None
    origin: Node
    destination: Node
    load_weight: float = 0.0
    avoid: frozenset = frozenset()  # resources and nodes to avoid
    purpose: str = "travel"  # "travel", "rest", "make_way", "charging", "step_aside"


@dataclass(frozen=True)
class Route:
    nodes: tuple[Node, ...]  # a simple path
    cost: float  # in the router's own unit; compare only within one router


class Router(Protocol):
    def route(self, request: RouteRequest, view: TrafficView) -> Route | None: ...


ShortestDistanceRouter(algorithm="dijkstra", *, max_states=1024)  # or "astar"; default router; cost = path length
FastestRouter(*, max_states=1024)  # cost = travel time with the AGV's limits, speed limits, turn_time / corner_speed
CongestionAwareRouter(base=FastestRouter(), wait_weight=1.0, horizon=60.0)  # heuristic; base exactly one of the two
# Dijkstra and FastestRouter keep at most max_states searches (one per origin and key; 0 keeps none); a count, not
# memory: set it lower on a large layout. CongestionAwareRouter's searches are its base's.
```

## Products

### SKU

```python
@dataclass(frozen=True)
class SKU:
    id: str
    weight: float
    volume: float
    attributes: tuple[tuple[str, Any], ...] = ()

    def get_attribute(self, key: str, default=None) -> Any: ...
```

## Pallets, positions and holders

```python
class Pallet:  # plain object, id "pallet-<n>"; not an entity
    id: str
    sku: SKU
    created_at: float
    tags: FrozenMap  # wire values, for a layer above
    holder: Position | AGV | None  # None once removed
    request: TransportRequest | None  # its open transport request


class Position:  # id "<holder id>/<index>"; holds at most one pallet
    id: str
    holder: Holder
    index: int
    node: Node  # the service node
    state: PositionState  # FREE, RESERVED (a mission will bring a pallet), OCCUPIED
    pallet: Pallet | None
    reserved_by: Mission | None
    exit_reserved_by: Mission | None  # the mission that will take the pallet


def create_pallet(position: Position, sku: SKU, *, tags: Mapping | None = None) -> Pallet: ...  # pallet.created
def remove_pallet(pallet: Pallet) -> None: ...  # pallet.removed; ValueError: on a vehicle, exit reserved, open request
def live_pallets(env) -> tuple[Pallet, ...]: ...  # creation order
```

A position changes at the physical event: `pallet.moved` is emitted at the end of a service. Conservation holds after every
event: each pallet is at exactly one position or on exactly one vehicle.

```python
class Holder:  # base of the entities that own positions
    positions: tuple[Position, ...]

    def service_nodes(self) -> frozenset[Node]: ...  # no vehicle may rest on one
    def free_positions(self) -> tuple[Position, ...]: ...
    def pallets(self, sku: SKU | None = None) -> tuple[Pallet, ...]: ...
    def check_reachable(self, position, agv, operation) -> str | None: ...  # a registered rule name, or None
    def service(self, position, pallet, agv, operation) -> Service: ...  # called once when a service starts
    def service_time(self, agv_type, position, operation, *, load_weight=0.0) -> float: ...
    def service_lock(self, position) -> simpy.Resource | None: ...  # an exclusive service
    def approach(self, position, operation) -> tuple[Node, ...]: ...
    def picked_up(self, position, pallet) -> None: ...  # hooks after the physical event
    def dropped_off(self, position, pallet) -> None: ...


@dataclass(frozen=True)
class Phase:
    name: str  # "lift", "descent", "travel_in", "travel_out" or the holder's own
    duration: float  # finite, >= 0
    distance: float = 0.0  # metres drained at the end; positive only with a positive duration
    loaded: bool = False  # pallet on board (the load weight of the drain)


@dataclass(frozen=True)
class Service:
    extra: float = 0.0  # the holder's time, added to the vehicle's base time in one timeout
    before: Phase | None = None  # before the base time
    after: Phase | None = None  # after the physical event
    leave: Phase | None = None  # drop-off only, in the mission state "leaving"
```

`Operation` is `"pick_up"` or `"drop_off"`. A service runs: the lock (vehicle in `OPERATIONAL_WAIT`), the state
`picking_up`/`dropping_off` and `SERVICE`, `before`, `extra + base time`, the physical event, `after`, `leave`, then the
lock is released.

### Buffer

```python
class Buffer(Holder):
    def __init__(
        self,
        *,
        env,
        name: str,
        node: NodeRef | PortRef,
        capacity: int,  # positions, an int >= 1
        source: Sequence[
            SKU
        ] = (),  # every position holds a pallet, refilled at each pick-up; position k: source[k % len]
        sink: bool = False,  # each drop-off removes the pallet
        initial: Mapping[SKU, int] | None = None,  # from position 0; not with a source
        pick_time: SamplerDescription | float | Callable[[Pallet], float] = 0.0,  # streams "<id>/pick", "<id>/put"
        put_time: SamplerDescription
        | float
        | Callable[[Pallet], float] = 0.0,  # number/description: managed; callable: opaque
        label: str | None = None,
    ) -> None: ...

    node: Node  # after preparation, read-only; a service node

    def available(
        self, sku: SKU
    ) -> Pallet | None: ...  # first pallet of the SKU with no exit reservation and no open request
```

A source cannot also be a sink or have `initial`. A buffer cannot be both a source and a sink: use two buffers on one node.
Recorded state: `pallets`, `skus`, `reserved`, `exits` (position id to pallet, SKU, mission) and `capacity`.

### Stand, Rack, StagingArea, Dock, Truck

```python
class Stand(Holder):  # one position "<id>/0" at one node; base time only
    def __init__(self, *, env, name: str, node: NodeRef | PortRef, label=None) -> None: ...

    position: Position
    pallet: Pallet | None


class Rack(Holder):
    def __init__(
        self,
        *,
        env,
        name: str,
        aisle: Sequence[NodeRef | PortRef],  # one node per vertical, distinct, in order along the aisle
        levels: Sequence[float],  # metres, from 0 up, strictly increasing
        sides: Sequence[RackSide] = ("left", "right"),  # RackSide = Literal["left", "right"]
        places_per_span: int = 1,  # len(aisle) is a multiple of it
        bay_width: float = 1.0,
        depth: float = 1.2,
        aisle_width: float = 3.0,  # outline only
        heading: float | None = None,  # degrees; required for one vertical
        label=None,
    ) -> None: ...

    def slot(self, span: int, place: int, side: RackSide, level: int) -> Position: ...
    def address(self, position: Position) -> RackSlot: ...  # RackSlot(span, place, side, level)
    def vertical(self, position) -> int: ...
    def height(self, position) -> float: ...
    def aisle_node(self, vertical: int) -> Node: ...

    serving: Mapping[str, str]  # position id -> vehicle id, a copy
```

Position index `((vertical * len(sides)) + sides.index(side)) * len(levels) + level`, `vertical = span * places_per_span +
place`. One `service_lock` for each vertical. Drop-off at height `h`: `before=Phase("lift", h / up_loaded)`,
`after=Phase("descent", h / down_unloaded)`; pick-up: `lift` `h / up_unloaded`, `descent` `h / down_loaded`; none at `h == 0`.
`check_reachable` answers `no_lift` above the floor for a type with `lift=None`. State: the holder fields, `serving` and
constants `capacity`, `levels`, `sides`, `verticals`, `places_per_span`, `bay_width`, `depth`, `aisle_width`.

```python
class StagingArea(Holder):
    def __init__(
        self,
        *,
        env,
        name: str,
        rows: Sequence[Sequence[NodeRef | PortRef]],  # rows[r][c]: node of row r, column c; equal lengths
        access: Sequence[tuple[NodeRef | PortRef, NodeRef | PortRef]],  # (start, end) of each row
        drop_off: Side = "start",
        pick_up: Side = "end",  # Side = Literal["start", "end"]; different
        pitch: tuple[float, float] = (1.2, 0.8),
        margin: tuple[float, float] = (0.2, 0.0),  # outline only
        heading: float | None = None,  # required for one column
        label=None,
    ) -> None: ...

    def position(self, row: int, column: int) -> Position: ...  # index row * columns + column
    def address(self, position) -> tuple[int, int]: ...
    def side(self, operation: Operation) -> Side: ...
    def lane(self, row: int) -> Lane: ...  # LayoutNotReady before the layout is prepared
    def lanes(self) -> tuple[Lane, ...]: ...
    def path(self, position, side: Side) -> tuple[Node, ...]: ...  # access node of `side` up to the position
    def reachable(self, position, side: Side) -> bool: ...  # no other position on the path occupied or reserved

    # check_reachable: "lane_blocked", or for a drop-off "lane_conflict", else None; approach(...) = path(...)


@dataclass(frozen=True, eq=False)
class Lane:
    area: StagingArea
    row: int
    nodes: tuple[Node, ...]  # start access node, the positions' nodes, end access node
    junctions: tuple[Node, Node]  # outside the area; service nodes
    zone: Zone  # the declared zone: capacity 1, hold_back, exactly the row's nodes

    def access(self, side: Side) -> Node: ...
    def path(self, node: Node, side: Side) -> tuple[Node, ...]: ...
```

Activation (or construction, after the layout is prepared) refuses with `LayoutError` naming the area, row and fault: a
consecutive pair of row nodes not joined both ways; an access node without exactly two neighbours (its row end and a
junction outside the area); not exactly one zone on the row, or of capacity other than 1, or without `hold_back`, or whose
nodes are not exactly the row's (segments between consecutive row nodes may be members); a position joined to a node of
another row or area; a junction that is a row node of another area. Positions, access nodes and junctions are service
nodes. `simulatte.intralogistics.lanes.lane_route(router, view, request, *, lane_nodes, head=(), tail=())` composes a route
with a row's path (internal to the fleet layer; every router call goes through it); `lane_nodes` maps each node of a lane
to its `Lane` (`fleet.executor.lanes`).

```python
class Dock(Entity):  # kind "dock"; one truck at a time
    def __init__(
        self, *, env, name: str, node: NodeRef | PortRef, length: float = 13.6, width: float = 2.4, label=None
    ) -> None: ...

    node: Node  # a service node
    truck: Truck | None


class Truck(Holder):  # kind "truck"; not a layout target
    def __init__(
        self, *, env, dock: Dock, capacity: int, name: str | None = None, label=None
    ) -> None: ...  # raises Trigger.TRUCK_ARRIVED

    inside: AGV | None  # set from the start of a service to its end

    def depart(
        self,
    ) -> tuple[Pallet, ...]: ...  # ValueError, nothing changed: left already, a position reserved or exit-reserved

    # (naming the mission), a vehicle inside, a pallet with an open request; else pallet.removed per pallet, truck.departed, entity.retired
```

A drop-off: `before=Phase("travel_in", t_in, length / 2, loaded=True)`, `leave=Phase("travel_out", t_out, length / 2)`, with
`t = (length / 2) / v_max` from `limits(load_weight, level).v_max` for a `KinematicProfile`, else
`speed_profile.travel_time(length / 2, load_weight, level)`; `level` is the battery share at the start of the service (1.0
without a battery); a non-positive or non-finite speed or time raises `ValueError` naming the type, an emptied battery fails the
run `battery_depleted`. `check_reachable` answers `no_pick_up` for a pick-up. State: the holder fields, `inside` and the
constants `capacity` and `dock`; a dock records `truck`, `length` and `width`. Events: `truck.arrived`, `truck.departed`.

## Vehicles

### AGVState

```python
class AGVState(Enum):  # exclusive; the durations sum to the observed time
    IDLE = auto()
    UNLOADED_TRAVEL = auto()  # any travel without a load (mission, parking, charging, making way)
    LOADED_TRAVEL = auto()
    SERVICE = auto()  # pick-up or drop-off
    TRAFFIC_WAIT = auto()  # a traffic claim leaves the vehicle waiting
    OPERATIONAL_WAIT = auto()  # a started mission waits for something that is not traffic
    CHARGING_WAIT = auto()  # waiting for a place at a charging station
    CHARGING = auto()


BUSY_STATES  # UNLOADED_TRAVEL, LOADED_TRAVEL, SERVICE, TRAFFIC_WAIT, OPERATIONAL_WAIT: what utilization() counts
```

### AGVType

```python
@dataclass(frozen=True)
class AGVType:
    name: str
    speed_profile: SpeedProfile
    battery_capacity: (
        float | None
    )  # None switches the battery off: nothing drains, agv.battery is None, charge is refused
    depletion_fn: Callable[[float, float, float], float] | None = None  # (distance, load_weight, speed) -> energy
    recharge_fn: Callable[[float, float], float] | None = None  # (current_level, target_level) -> time
    load_time: SamplerDescription | float | Callable[[], float] = (
        0.0  # a pick-up's base time; bound per AGV: "<agv id>/load"
    )
    unload_time: SamplerDescription | float | Callable[[], float] = 0.0  # a drop-off's base time: "<agv id>/unload"
    length: float | None = None  # required by ReservationController
    min_gap: float = 0.0  # extent = length + min_gap
    corner_speed: Callable[[float], float] | None = None  # heading change (rad) -> speed cap at the node
    turn_time: Callable[[float], float] | None = None  # heading change (rad) -> wait at rest before leaving
    idle_power: float = 0.0  # energy per unit time outside CHARGING, accounted lazily
    width: float | None = None  # keyword-only; descriptive
    compatible: Callable[[Pallet | Position], bool] = lambda item: True  # keyword-only; pure
    lift: LiftSpeeds | None = None  # keyword-only; for holders with positions above the floor
```

`depletion_fn`, `corner_speed`, `turn_time`, `compatible`, a profile's `limits` and the `travel_time` of a profile without
`limits` must be pure: they are also called for arcs and turns that are never travelled, and the routers keep searches
that used them. All vehicles of a fleet share one type.

Default depletion: `distance * 1.0`. Default recharge: `(target - current) * 1.0`.

### AGV

```python
class AGV:
    def __init__(
        self, *, env, agv_type: AGVType, agv_id: str | None = None, initial_node: NodeRef | PortRef | None = None
    ) -> None: ...

    agv_id: str
    agv_type: AGVType
    current_node: Node | None  # after preparation; assign a canonical node of the resolved network only
    pallet: Pallet | None  # on board
    mission: Mission | None  # in progress
    queue: tuple[Mission, ...]  # confirmed, not started
    fleet: Fleet | None
    load_weight: float  # property: the weight on board, 0.0 when empty
    loaded: bool  # property
    battery: Battery | None
    state: AGVState  # property

    heading: float | None  # direction of the last arc traversed; None after placement

    def battery_level_now(self) -> float | None: ...  # level with unaccounted idle power taken off; changes nothing
    def utilization(self) -> float: ...  # fraction of time in BUSY_STATES
    def state_percentage(self, state) -> float: ...
    def time_allocation(self) -> dict[AGVState, float]: ...
```

An emptied battery (idle power overdrawn it, or its level is exactly 0) fails the run with `RunFailure(battery_depleted)`
when a decision looks at the vehicle's route (the view's `route_cost` and `energy`, the fleet's route checks, a make-way
request, `View.standard_target`, a travel that finds no route), under every router; a route query (`route_cost`, `energy`,
the fleet's route checks) about a vehicle at 0 on the node of a station of its fleet does not fail and answers "no route",
while a request to move it (make-way, `standard_target`, a travel) does.

```python
@dataclass(frozen=True)
class LiftSpeeds:  # m/s, each finite and positive
    up_loaded: float
    up_unloaded: float
    down_loaded: float
    down_unloaded: float
```

### TrapezoidalProfile

```python
class TrapezoidalProfile:
    def __init__(
        self,
        max_speed: float,
        acceleration: float,
        deceleration: float,
        battery_degradation_fn: Callable[[float], float] | None = None,  # battery_pct -> speed_factor
        load_speed_factor_fn: Callable[[float], float] | None = None,  # load_weight -> speed_factor
    ) -> None: ...

    def travel_time(self, distance, load_weight=0.0, battery_level=1.0, speed_limit=None) -> float: ...
    def limits(self, load_weight=0.0, battery_level=1.0) -> Kinematics: ...  # v_max, accel, decel
```

A profile with `limits` moves in runs and passes nodes at speed; one without is traversed rest to rest.

Default battery degradation: `lambda level: level` (proportional). Default load factor: `lambda _: 1.0` (no effect).

### Battery

```python
class Battery:
    def __init__(self, capacity, initial_level=None, depletion_fn=None, recharge_fn=None) -> None: ...

    capacity: float
    level: float
    level_pct: float  # property, 0-1

    def estimate_energy(self, distance, load_weight, speed) -> float: ...
    def consume(self, amount) -> None: ...  # raises Depleted (the AGV turns it into RunFailure) below -1e-9 * capacity
    def recharge(self, amount) -> None: ...
    def recharge_time(self, target_pct=1.0) -> float: ...
```

There are no thresholds on the battery or the type: a charging slot owns them.

## Facilities

### ChargingStation

```python
class ChargingStation:
    def __init__(
        self,
        *,
        env,
        name: str,
        node: NodeRef | PortRef,
        n_slots: int,
        recharge_time=None,  # number | description | (current_level, target_level) -> time; stream "<name>/recharge"
    ) -> None: ...  # ValueError for n_slots below 1

    node: Node  # after preparation, read-only
    available: int  # places neither taken nor reserved
    occupants: tuple[AGV, ...]  # on their places, charging or not
    reserved: tuple[AGV, ...]
    queue: tuple[AGV, ...]  # charge requests waiting for a place, oldest first

    def reserve(self, agv) -> None: ...  # charging.reserved; ValueError without a place
    def request(self, agv) -> None: ...  # charging.requested: queue the request, reserve nothing
    def arrive(self, agv) -> None: ...  # charging.started: the vehicle takes its reserved place
    def leave(self, agv) -> AGV | None: ...  # charging.left; the oldest request gets the place (returned)
    def recharge(
        self, agv, target_pct=1.0
    ) -> ProcessGenerator: ...  # an occupant only; charging.ended; ValueError otherwise
```

`charging.ended` is only the end of a charge at a place: no delta, no place freed (an interrupted charge emits none).

A place is held until the vehicle leaves the station's node, even after its level is reached. `Fleet.charge` makes
these calls; use them directly only to build a layer above.

### ParkingArea

```python
class ParkingArea:
    def __init__(self, *, env, name: str, node: NodeRef | PortRef, capacity: int) -> None: ...

    node: Node  # after preparation, read-only
    capacity: int
    available: int  # capacity - len(parked) - len(reserved)
    parked: tuple[AGV, ...]
    reserved: tuple[AGV, ...]

    def reserve(self, agv) -> None: ...  # parking.reserved, at the decision of a move
    def arrive(self, agv) -> None: ...  # parking.entered; before activation: records a vehicle that starts on the node
    def release(self, agv, reason) -> None: ...  # parking.released: "preempted" or "stopped"
    def leave(self, agv) -> None: ...  # parking.left
```

## Missions

### MissionState

```python
class MissionState(Enum):
    CONFIRMED = "confirmed"  # also again after a give-up
    UNLOADED_TRAVEL = "unloaded_travel"
    PICKING_UP = "picking_up"
    LOADED_TRAVEL = "loaded_travel"
    DROPPING_OFF = "dropping_off"
    LEAVING = "leaving"  # only for a drop-off whose holder has a leave phase
    CONCLUDED = "concluded"
    REVOKED = "revoked"
```

### Mission

```python
class Mission:  # plain object, id "mission-<n>"; made by Fleet.assign
    id: str
    fleet: Fleet
    agv: AGV
    pallet: Pallet
    origin: Position
    destination: Position
    after: Mission | None  # the mission it follows in the queue
    request: TransportRequest | None
    state: MissionState
    confirmed_at: float
    started_at: float | None  # the last start
    picked_up_at: float | None
    dropped_off_at: float | None
    concluded_at: float | None
    give_ups: int
    live: bool  # property: neither concluded nor revoked
```

## Traffic

### FreeFlowController

Grants every claim at once; no entities, no traffic events. Default when `traffic_controller` is omitted from
`Fleet`. One instance serves the network of one environment.

### ReservationController

```python
class ReservationController:
    def __init__(
        self,
        *,
        env,
        graph: GraphRef,  # layout.graph()
        node_capacity: int = 1,  # fallback capacity; capacities and zones are declared with the network
        derive_corridors: bool = True,
        hold_back_dead_ends: bool = True,
        policy: TrafficPolicy | None = None,  # default StandardTrafficPolicy()
        priority_fn: Callable[[AGV], float] | None = None,  # higher first; pure, called an unspecified number of times
        no_corridor: Iterable[str] = (),  # node ids that no corridor is derived over
        passing_speed: float | None = None,  # positive and finite, else ValueError; None: passing costs nothing
    ) -> None: ...
```

Claims nodes, segments (`"<a>~<b>"`), zones and derived corridors (`"corridor:<node>"`; none through a staging row) all
or nothing. With `passing_speed=s`, a claim granted on a `passing=True` segment that another vehicle holds in the
opposite direction carries a `Passing(segment, stretch, speed)` in `Granted.passings`: the vehicle crosses that segment
under the cap `L / (L/v + e (1/s - 1/v))`, `e = min(L, (E1 + E2) / 2)` (`E` = length + min_gap, `v` the arc's cap
without it); decided at the grant, per segment, for that crossing only. A vehicle at rest on a node of capacity above 1
holds nothing behind it and is passed free; two point vehicles pass free, a point and a body over half the body's
extent (the vehicle granted second pays, whichever it is); routers and estimates do not anticipate passing. A profile
without kinematic limits gets the cap as `speed_limit`, so one that ignores `speed_limit` pays nothing. Node capacity: declared on the network, else the facilities on the node, else `node_capacity`. Fleets register before activation;
every vehicle type needs `length`. Placing more AGVs on a node than its capacity raises `RuntimeError` at
activation. Emits `traffic.reserved`, `traffic.released`, `traffic.wait_started`, `traffic.wait_ended`,
`traffic.wait_stuck` and `traffic.deadlock`.

```python
# The value a declared zone resolves to (read it from `traffic.network.zones`); declare zones with the network.
Zone(id: str, members: tuple[Node | tuple[Node, Node], ...], capacity: int = 1, hold_back: bool = False)

StandardTrafficPolicy(*, reroute_after=30.0, max_detour=1.5, max_resolutions=8, max_give_ups=3, retry_after=1.0)
# GiveUp only while wait.give_ups < max_give_ups: a mission's give-ups, or for a rest or make-way move the vehicle's
# give-ups of moves since one of its moves arrived or one of its missions concluded
WaitOnly()  # keeps waiting, breaks no deadlock (the run fails), answers StayIdle() to make_way_target


class TrafficPolicy(Protocol):
    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]: ...
    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]: ...
    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | StayIdle | None: ...


# Reactions
KeepWaiting(review_after=None)
Reroute(avoid=frozenset(), max_cost_ratio=None)
StepAside(target=None)
GiveUp(retry_after=1.0)  # positive and finite
```

### TrafficKPIs

`TrafficKPIs(fleet).attach(env)`: `blocked_time`, `waits`, `stuck_waits`, `deadlocks_resolved`,
`deadlocks_unresolved`, `reroutes`, `make_way_moves`, `give_ups`, keyed `"<fleet id>/<kpi>"`; each 0, not absent, for a
window that was observed (a length, or closed at the warm-up), so all 0 under `FreeFlowController`; none before the
warm-up ends.

## Fleet

```python
class Fleet:
    def __init__(
        self,
        *,
        env,
        graph: GraphRef,  # layout.graph()
        vehicles: Sequence[AGV],  # one AGVType (ValueError otherwise)
        parking_areas: Sequence[ParkingArea] = (),
        charging_stations: Sequence[ChargingStation] = (),
        traffic_controller: TrafficController | None = None,  # default: FreeFlowController()
        router: Router | None = None,  # default: ShortestDistanceRouter()
        lookahead_margin: float = 0.0,  # claims held ahead beyond the braking distance
        rules: MissionRules | None = None,  # the hook of a layer above
        name: str | None = None,  # entity id (default fleet-<n>)
        label: str | None = None,
    ) -> None: ...

    # Commands: validated completely, applied completely or InvalidDecision(rule, message) with nothing changed.
    def assign(self, pallet, destination: Position, agv, after: Mission | None = None) -> Mission: ...
    def revoke(self, mission) -> None: ...  # a confirmed mission only (mission_started)
    def replace_pallet(self, mission, pallet) -> None: ...
    def send(self, agv, target: Node | ParkingArea | ChargingStation, purpose: SendPurpose) -> None: ...
    def charge(self, agv, station, until: float = 1.0) -> None: ...  # 0 < until <= 1

    # Queries
    def current(self, agv) -> Mission | None: ...
    def queue(self, agv) -> tuple[Mission, ...]: ...
    def busy(self, agv) -> bool: ...  # a mission, a move, or a charge travelling or charging
    def moving(self, agv) -> bool: ...  # on a rest or make-way move, which assign and charge interrupt
    def charging(self, agv) -> bool: ...  # a charge, from the command until the vehicle leaves the station's node
    def delayed(self, agv) -> bool: ...  # standing out the retry delay of a give-up (a mission's or a charge's travel)
    def move_returned(self, agv) -> SendPurpose | None: ...  # a move that ended at this instant where it started
    def move_ended(self, agv) -> SendPurpose | None: ...  # a move that ended at this instant, arrived or given up
    # where its next travel starts: the stop node of a moving vehicle; with pick_up, for a mission that picks up there
    # (not on a junction of the row it enters first)
    def start_node(self, agv, *, pick_up=None) -> Node: ...

    service_nodes: frozenset[Node]  # property: stations' nodes and every holder's service nodes

    def make_way(self, agv, target=None, *, concerned=()) -> bool: ...  # asks the coordinator; False without one

    executor: MissionExecutor  # carries out the missions, moves and charges; its `lanes` maps lane nodes to lanes


SendPurpose = Literal["rest", "make_way", "charging"]
```

`assign` checks, in order: `unknown_vehicle`; `pallet_not_at_position`, `pallet_taken`, `same_position`; `holder_retired`,
`destination_not_free`; `incompatible`; `vehicle_charging`; `vehicle_busy` (or `queue_order` with `after`); the holders'
`check_reachable`; `rules.check_assign`; `unreachable` (a route to the pallet's node and from there to the destination's).
`send` checks `unknown_vehicle`, `vehicle_busy` (a vehicle whose charge is queued at a full station and that stands still
may rest or make way whatever its queue; one standing out a retry delay may make way), `unknown_station`, `same_node`,
`parking_full`, `unreachable`, and for the purpose `rest` `target_is_service_node`. `charge` checks `unknown_vehicle`,
`no_battery`, `vehicle_busy`, `vehicle_charging`, `unknown_station`, `invalid_level`, `level_reached`,
`rules.check_charge`, `unreachable`. A mission given to a moving vehicle interrupts the move. Commands called before
activation raise `LayoutNotReady`.

```python
class MissionRules:  # every method does nothing; override to add a layer's rules
    def check_assign(self, fleet, pallet, destination, agv, after) -> str | None: ...
    def check_revoke(self, mission) -> str | None: ...
    def check_replace(self, mission, pallet) -> str | None: ...
    def check_charge(self, agv, station) -> str | None: ...
    def confirmed(self, mission) -> None: ...
    def revoked(self, mission) -> None: ...
    def replaced(self, mission, previous) -> None: ...
    def charging(self, agv) -> None: ...
    def concluded(self, mission) -> None: ...
    def departed(self, agv, node) -> None: ...
```

A check returns a name registered with `register_rules(names)` (`ValueError` otherwise).

## Coordinator

```python
class Coordinator:
    def __init__(
        self,
        *,
        env,
        fleets: Sequence[Fleet],
        controller: Controller | None = None,  # default: a Controller without slots
        max_round_decisions: int = 10_000,  # more items in one round fail the run as "stalled"
        name: str | None = None,  # default coordinator-<n>
        label: str | None = None,
    ) -> None: ...  # one per environment, built before activation

    @staticmethod
    def of(env) -> Coordinator | None: ...

    controller: Controller
    fleets: tuple[Fleet, ...]  # property
    requests: tuple[TransportRequest, ...]  # open requests, in opening order
    view: View

    def add(self, fleet) -> None: ...  # before activation
    def request(self, pallet, destination: Position | Holder) -> TransportRequest: ...
    def cancel(self, request) -> None: ...  # ValueError for a request that is not open
    def raise_trigger(self, trigger: StrEnum, subject=None) -> None: ...
    def make_way(self, agv, target=None, *, concerned=()) -> bool: ...  # for the traffic controller
    def released(self, agv, resources) -> None: ...  # a controller of occupancy frees resources of agv: WAY_FREED

    # hooks of a layer above
    def before_round(self) -> None: ...
    def apply(self, item) -> tuple[str, ...]: ...  # validate and apply a decision; InvalidDecision
    def inputs(self, item) -> dict: ...  # the inputs of the diagnosis of an invalid decision


@dataclass(eq=False)
class TransportRequest:  # id "request-<n>"
    id: str
    pallet: Pallet
    destination: Position | Holder
    opened_at: float
    mission: Mission | None  # set when an Assign closes it
    open: bool  # property
```

The round runs in the settle pass of an instant at which a trigger was raised: `before_round()`, then `controller.decide(view)`
with each answer applied before the next question, then the ready vehicles start, the service-node rule is checked and idle
vehicles go to their traffic controller. A request closed by an `Assign` stays closed when its mission is revoked.
`coordinator.request` raises `ValueError` for a pallet not at a position or with an open request. Events: `request.opened`,
`request.closed`, `decision.applied`.

## Controller, decisions and slots

```python
class Trigger(StrEnum):
    REQUEST_OPENED = "request_opened"
    PALLET_CREATED = "pallet_created"
    POSITION_FREED = "position_freed"
    POSITION_FILLED = "position_filled"
    VEHICLE_IDLE = "vehicle_idle"
    VEHICLE_READY = "vehicle_ready"
    MISSION_RETURNED = "mission_returned"
    PLACE_FREED = "place_freed"
    # WAY_FREED: another vehicle released what blocks a vehicle a stock rest slot keeps; subject that vehicle
    WAY_FREED = "way_freed"
    TRUCK_ARRIVED = "truck_arrived"
    TIMER = "timer"
    # a layer above defines its own StrEnum; the coordinator accepts a member of any


class Controller:
    def __init__(
        self, *, charging: Charging | None = None, dispatch: Dispatch | None = None, rest: Rest | None = None
    ) -> None: ...

    asking: str  # the slot being asked: "charging", "dispatch", "rest"; a joint controller sets its own
    decides_rest: bool  # property: True when the rest slot is set

    def listens(self) -> frozenset[StrEnum]: ...
    def decide(
        self, view: View
    ) -> Iterator[Decision | Wait]: ...  # charging, dispatch, rest; override to decide jointly


# Slots: a `listens: frozenset[StrEnum]` attribute and `decide(view)`
class Dispatch(Protocol):
    def decide(self, view: View) -> Assign | Wait | None: ...


class Rest(Protocol):
    def decide(self, view: View) -> Send | Stay | Wait | None: ...


class Charging(Protocol):
    def decide(self, view: View) -> Charge | Wait | None: ...


# Decisions (frozen dataclasses)
Assign(pallet, destination, agv, after=None, request=None)
Revoke(mission)
ReplacePallet(mission, pallet)
Send(agv, target, purpose="rest")
Charge(agv, station, until=1.0)
Stay(
    agv
)  # illegal on a service node the standard search can leave (stay_on_service_node), for a vehicle not idle (not_idle)
Wait(until)  # later than now (wait_not_later); one pending retry per slot; math.inf schedules nothing


class InvalidDecision(Exception):
    def __init__(self, rule: str, message: str, *, slot: str | None = None) -> None: ...

    rule: str
    message: str
    slot: str | None


def register_rules(names: Iterable[str]) -> None: ...  # adds to control.RULES
```

An `Assign` of a pallet that has an open request must name it (`request_mismatch` otherwise); `request_closed` for a closed
request. An invalid decision found by the round fails the run with `RunFailure("invalid_decision")`; its diagnosis holds the
slot, the decision (`repr`), the rule and the inputs.

### View

Queries only (28): `now`, `raised()`, `fleets()`, `requests()`, `idle_vehicles(fleet=None)`, `ready_vehicles(fleet=None)`,
`moving_vehicles(fleet=None)`, `busy(agv)`, `charging(agv)`, `move_returned(agv)`, `move_ended(agv)`, `delayed(agv)`, `queue(agv)`, `node(agv, *, pick_up=None)`, `level(agv)`,
`capacity(agv)`, `on_service_node(agv, node=None)`, `standard_target(agv, *, parking=True)`, `made_way_from(agv)`,
`free_positions(holder)`, `first_free(destination, agv=None)`, `pallets(sku=None, *, holder=None, available=False)`,
`route_cost(agv, origin, destination, *, load_weight=0.0, purpose="travel", loaded=False)`,
`energy(agv, origin, destination, *, load_weight=0.0, loaded=False)`, `stations(fleet)`, `station_use(station)`,
`parking(fleet)`, `parking_free(area)`. Idle: nothing in progress, no queued mission, no charge. Ready: a queued mission,
nothing in progress, no charge waiting for a place and no retry delay. `moving_vehicles` may hold a vehicle with a queued
mission, to which `Assign(after=None)` is refused `vehicle_busy`. A position given where a node is wanted stands for its
node. `route_cost` and `energy` give `inf` without a route and fail the run for an emptied battery (see AGV).

## Stock slots

```python
NearestIdle()  # dispatch: the idle vehicle of least (route cost, id) takes the oldest request it can serve
RoundRobin()  # dispatch: candidates in turn
StayInPlace()  # rest: moves a vehicle that must move (charged on its station, or on a service node) to the standard-search node
NearestParking()  # rest: idle vehicles go to the parking area with a place of least route cost
# charging: level/capacity <= threshold; station of least cost among those the level covers
ThresholdThenFull(threshold=0.2, until=1.0)
# charging: before a mission the level does not cover (plus the way to a station and the reserve)
EnergyAware(reserve=0.0, until=1.0)
```

Dispatch slots listen to `REQUEST_OPENED`, `VEHICLE_IDLE`, `POSITION_FREED`, `PALLET_CREATED` and `TIMER`; rest slots to
`VEHICLE_IDLE`, `PLACE_FREED` and `WAY_FREED`; charging slots to `VEHICLE_IDLE` and `VEHICLE_READY`. The rest slots
decide rest once, when a vehicle ends a mission or a charge (none for a vehicle that may stay and has just ended a rest or
make-way move). A vehicle that must move and has no target is kept, with no `Wait`: it is asked again only when another
vehicle releases what blocks it (`WAY_FREED`, raised by `Coordinator.released(agv, resources)`, which
`ReservationController` calls at every release; a traffic controller of your own that controls occupancy must call it
too) or at a `PLACE_FREED`. They never send a vehicle queued at a full station to a parking area. A model with charging and no rest slot keeps charged vehicles on their
stations.

## Metrics

Collectors are bound to a fleet and attached with `collector.attach(env)` (before the run); `env.collectors` lists them.
None is attached by default.

### FleetTimeSeries

```python
class FleetTimeSeries(Collector):
    def __init__(self, fleet: Fleet) -> None: ...

    fleet_utilization_ts: list[tuple[float, float]]
    open_requests_ts: list[tuple[float, int]]
    throughput_ts: list[tuple[float, int]]
    buffer_fill_ts: dict[str, list[tuple[float, int]]]  # buffer id -> (t, pallets)

    def plot_fleet_utilization(self) -> None: ...
    def plot_open_requests(self) -> None: ...
    def plot_throughput(self) -> None: ...
    def plot_buffer_fill(self) -> None: ...
```

### FleetKPIs

`FleetKPIs(fleet)`: window-aware (warm-up from `env.configure_kpis`), keyed `"<fleet id>/<kpi>"`, merged into
`env.fingerprint().kpis`. Time-weighted: `time_idle`, `time_unloaded_travel`, `time_loaded_travel`, `time_service`,
`time_traffic_wait`, `time_operational_wait`, `time_charging_wait`, `time_charging` (shares of the vehicles, summing to 1),
`utilization`. Over the missions concluded in the window: `missions`, `throughput`, `mission_time` (confirmation to
conclusion), `empty_leg_time` (first start to the pallet on board), `loaded_leg_time` (pallet on board to conclusion),
`mission_distance` (arcs travelled plus the distance of service phases), `request_wait` (request opened to closed with a
mission of the fleet). `energy_consumed`, `energy_charged` (falls and rises of the levels, the idle power not yet accounted
included) and `charges`. `missions` and `charges` are 0, not absent, for a window that was observed; a mean without
observations, and a rate, share or energy over a window of length 0, is absent. A run that fails reports them over the
window up to the failure.

## Builder

### build_simple_system

```python
def build_simple_system(
    env,
    *,
    n_agvs: int = 2,
    agv_max_speed: float = 2.0,
    agv_acceleration: float = 1.0,
    agv_battery_capacity: float | None = 100.0,
    products: Sequence[SKU] | None = None,  # default SKU("A", 1.0, 0.1) and SKU("B", 2.0, 0.2)
    source_capacity: int = 100,
    sink_capacity: int | None = None,  # default max(2, n_agvs)
    prefix: str = "",  # entity id prefix, to host several systems in one env
    layout=None,  # default env.layout
    nodes=None,  # role -> NodeRef | PortRef, required when the layout already has a network
    traffic_controller=None,
    router=None,
    agv_length: float | None = None,  # required by ReservationController
    agv_width: float | None = None,
    controller: Controller | None = None,  # not accepted when the environment has a coordinator
) -> SimpleSystem: ...


@dataclass(frozen=True)
class SimpleSystem:
    coordinator: Coordinator
    fleet: Fleet
    agvs: tuple[AGV, ...]
    source: Buffer  # "WH-A" at WH_A_OUT, with pallets of the products
    sink: Buffer  # "WH-B" at WH_B_IN
    charging_station: ChargingStation  # "CS-CENTER" at N2
    parking_area: ParkingArea  # "PA-N1" at N1, with the vehicles parked
    graph: GraphRef

    def transfer(
        self, sku: SKU | None = None
    ) -> TransportRequest: ...  # ValueError naming the SKU when no pallet is available
```

Builds on `env.layout`. With no declared network it declares a 5-node linear graph (WH_A_OUT, N1, N2, N3, WH_B_IN); with
one, `nodes` maps these role names to handles. With no `controller` it makes the coordinator `coordinator` with
`Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())`; a coordinator of the
environment is joined instead. AGVs are named `vehicle-<i>` (`<prefix>agv-<i>` with a prefix). A threshold of 0.6 leaves the
default 100-unit battery enough for the worst case between two decisions; `ThresholdThenFull()` (0.2) fails the run with
`battery_depleted` after four deliveries.

## Plant warehouse model

`simulatte.intralogistics.plant` (nothing outside it imports it; `import simulatte.intralogistics` does not load it). The site
states every rule, formula and default in its reference pages, under <https://simulatte.dev/plant/reference/>.

### Configuration

```python
@dataclass(frozen=True)
class PlantConfig:  # demand, production, docks, warehouse, network, fleets, energy, run, origins
    demand: DemandConfig  # skus, sku_count, Q, composition, order_interarrival_time, order_lead_time, arrival_deviation, loading_time_allowance
    production: ProductionConfig  # pallet_production_time, N_lines, line_utilization, k, safety_factor_k, k_initial, max_iterations_k
    docks: DockConfig  # N_docks, staging_areas_by_dock, g_s, g_d, dock_utilization
    warehouse: WarehouseConfig  # warehouse_layout, rack_span_positions, n_levels, pallet_*, clearances, aisle_clear_width, n_cross_aisles, l_cross_aisles, N_x, N_y, aspect_ratio, target_occupancy, search_radius
    network: NetworkConfig  # d_1, d_2, d_3, interface_movements, node_capacity, cross_aisle_capacity, congestion, passing_speed (optional), parking_capacity
    fleets: FleetsConfig  # A, B, C (VehicleConfig: ..., vehicle_length, min_gap, vehicle_width (optional, drawing only)), N_A, N_B, N_C, fleet_utilization, fleet_availability, management_AB, management_C
    energy: EnergyConfig  # battery, E_max, consumption_by_meter, charging_rate, initial_charge
    run: RunConfig  # warm_up, observation_duration, replication_count, seed
    origins: Mapping[str, Literal["default", "computed"]] = {}  # a path that is absent is given

    def origin(self, path: str) -> Literal["given", "default", "computed"]: ...
    def get(self, path: str) -> Any: ...  # KeyError for a path that names nothing
    def replace(self, path: str, value: Any, *, origin: str = "given") -> PlantConfig: ...  # dependent defaults follow
    def with_overrides(self, values: Mapping[str, Any]) -> PlantConfig: ...  # keys: dotted paths, or "__" for "."
    def with_defaults(self) -> PlantConfig: ...  # a dependent default with origin "default" is recomputed
    def to_dict(self) -> dict: ...
    def to_json(self) -> str: ...  # schema "simulatte.plant-config", version 1, sorted keys, numbers as their own text
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PlantConfig: ...  # ValueError for an unknown key
    @classmethod
    def from_json(cls, text: str) -> PlantConfig: ...
    @classmethod
    def read(cls, path) -> PlantConfig: ...
    def write(self, path) -> None: ...
```

A count is an `int` (a bool or a decimal is kept as given and reported by `validate`); any other number is a `Decimal`, a float
through its `repr`. The part classes, `Dist` (`constant`, `exponential`, `uniform`, `gamma`, `triangular`), `SkuRecord`,
`CustomComposer` and `Profiles` are importable from the package.

The reference plants are functions: `sr01_config()` (the small reference plant), `sr02_config()`, `sr03a_config()`,
`sr03b_config()` and `sr04_config()` (the large one) each return a new `PlantConfig` with every count given (test data, not a recommended plant; none names a policy;
vehicles 2.0 m long, 0.8 m wide, gap 0.5 m, `network.passing_speed` 0.5 m/s: override `vehicle_length` and `min_gap` to 0,
`vehicle_width` and `passing_speed` to None for point vehicles),
and `FixedComposer` (with `FixedComposer.record(*pairs)`, the record of a fixed composition) is the composer they name, used as
`builtin_demand(composer=FixedComposer())`. `Profiles.automatic(*, profile_count=4, code_shares=..., pallet_shares=...,
profiles_per_sku_min=1, profiles_per_sku_max=2, profile_seed=9960710, **fields)` is the short form of the demand: a composition
in automatic mode with those values written into the record (origin given; a keyword that is no field of `Profiles`, or
`profile_mode`, raises `TypeError` naming `Profiles.automatic()`); `Profiles(profile_mode="automatic")` alone is refused.
`concentration_mode` defaults to `simplified` (origin default); `advanced` must be named, and manual profiles that give an
`alpha` with no mode named are refused by `validate` (an `alpha` written by `prepare_demand` is exempt).

```python
def validate(config: PlantConfig, *, complete: bool = True) -> tuple[Problem, ...]: ...  # errors, and three warnings under `congestion`: end_aisle_deadlock (transverse, `cross_aisle_capacity` 1), vehicle_blocks_junction (`vehicle_length + min_gap` above the way from a service point to its junction), passing_speed_unused (every vehicle a point) (severity error | warning | notice; the sizer's warnings are Problems); never corrects
@dataclass(frozen=True)
class Problem: path: str; value: str; constraint: str; rule: str; severity: Literal["error", "warning", "notice"] = "error"
class ConfigError(ValueError): problems: tuple[Problem, ...]

def size(demand: DemandSummary, targets: Targets, base: PlantConfig) -> SizingReport: ...
DemandSummary.from_config(config, *, pallet_shares=None); Targets.from_config(config)
class SizingReport:  # config (None after an error), inputs, values, candidates, iterations, k_mode, utilizations, warnings, errors; ok, to_dict()
# utilizations: lines, A, B, C, docks, staging (from the release), staging_from_retrieval (from min(k, T_B) before the
# appointment), aisles (lambda_p x (t_mission_A + t_aisle_B) / n_aisles, one active mission per aisle)
# warnings: after the sizer's other warnings, one (path `utilizations.<lines|A|B|C|docks|staging_from_retrieval|aisles>`)
# for each nominal utilisation at or above `sizing.UTILIZATION_WARNING_THRESHOLD` (0.85, exact); `staging` is never warned.
# The formulas guarantee neither punctuality nor the absence of queues

def plant_geometry(config: PlantConfig) -> PlantGeometry: ...  # exact fractions; ConfigError for an invalid configuration
def plant_network(geometry: PlantGeometry, config: PlantConfig, *, backbone_lanes: Literal[1, 2] = 2) -> PlantNetwork: ...
class PlantNetwork: graph, capacities, zones, roles, service_nodes; aisle_zones, aisle_nodes()
```

### Builder and the plant

```python
def plant_environment(
    config: PlantConfig, **kwargs
) -> Environment: ...  # Environment(seed=run.seed, ...) with configure_kpis(warmup=run.warm_up)
def preflight(config: PlantConfig, controller: PlantController) -> Preflight: ...  # required, missing, ok
def build_plant(
    env: Environment, config: PlantConfig, *, controller: PlantController, demand: DemandFactory | DemandTrace
) -> Plant: ...


# ConfigError, PreflightError, ValueError (a coordinator already exists, env.warmup != run.warm_up, a name clash, a trace whose SKUs
# are not the configuration's), RuntimeError (activated), LayoutError (a network is declared). Uses the environment's seed, never run.seed.


class Plant:  # env, config, geometry, network, coordinator, lines, stands, racks, areas, docks, fleets, parking, stations, traffic_controller, router, horizon
    def fleet_of(self, role: Literal["A", "B", "C"]) -> Fleet: ...
    def orders(self) -> tuple[ShippingOrder, ...]: ...

    demand_trace: DemandTrace  # the orders issued so far

    def run(self) -> None: ...  # env.run(until=horizon)
    def attach_kpis(self) -> PlantCollectors: ...  # before activation; RuntimeError after, nothing attached
```

Ids: `line-L<i>`, `stand-L<i>`, `rack-W<k>`, `area-<g>.<a>`, `dock-D<g>`, `parking-<f>`, `station-<f>`, `fleet-A`, `fleet-B`,
`fleet-C` (`fleet-AB` under shared management), `coordinator`, vehicles `<key>-<i>`, trucks `truck-order-<n>`; nodes use `:`.

### Slots, view and decisions

```python
class PlantController(Controller):
    def __init__(self, *, area_assignment=None, storage=None, retrieval=None, missions_ab=None, missions_c=None,
                 rest=None, charging=None, traffic=None, routing=None, uses_helpers: bool = True) -> None: ...
# A joint controller overrides decide(view) and is required only traffic and routing.

class AreaAssignment(Protocol):  listens: frozenset[StrEnum]; def decide(self, view: PlantView) -> AssignArea | Wait | None
class Storage(Protocol):         def choose(self, view, pallet) -> Sequence[Position]      # free, unreserved rack slots, best first
class Retrieval(Protocol):       def choose(self, view, order, sku) -> Sequence[Pallet]    # available pallets of the SKU, best first
class MissionsAB(Protocol):      listens; def decide(self, view) -> Assign | Revoke | ReplacePallet | Wait | None
class MissionsC(Protocol):       listens; def decide(self, view) -> Assign | Revoke | Wait | None
@dataclass(frozen=True) class AssignArea: order: ShippingOrder; area: StagingArea
```

The round's order: area assignment, charging, missions A and B, missions C, rest. `PERMITTED` maps a slot to the decisions it may
answer; a missions slot answers its own mission types only (`not_permitted`). Trigger sets: `AREA_ASSIGNMENT_TRIGGERS`,
`MISSIONS_AB_TRIGGERS`, `MISSIONS_C_TRIGGERS`, `REST_TRIGGERS`, `CHARGING_TRIGGERS`; `PlantTrigger` members: `ORDER_ISSUED`,
`ORDER_RELEASED`, `LINE_FREED`, `PALLET_READY`, `PALLET_STORED`, `MISSION_REVOKED`, `AREA_ASSIGNED`, `COLUMN_OPENED`,
`PALLET_STAGED`, `ROW_LEFT`, `AISLE_LEFT`, `COLUMN_DONE`, `AREA_FREED`, `TRUCK_IN_YARD`, `TRUCK_ADMITTED`, `DOCK_FREED`,
`ORDER_COMPLETED`, `DEDICATION_ENDED` (`ROW_LEFT` and `AISLE_LEFT` come from `PlantRules.departed`). `PLANT_RULES` holds the plant's
rule names; the diagnosis' `rule` is the name, to compare as given.

`PlantView` (the generic `View` and): `k`, `config`, `orders()`, `releasable()`, `eligible()`, `lines()`, `batches()`,
`ready_pallets()`, `ready_at(pallet)`, `racks()`, `free_slots()`, `level_height(slot)`, `entered_at(pallet)`, `aisle_of(slot)`,
`vehicle_aisle(agv)`, `held_aisles(agv)`, `row_of(position)`, `vehicle_row(agv)`, `held_rows(agv)`,
`stock(sku)`, `commitment(pallet)`, `commitment_states(order, sku=None)`,
`ordinal(pallet)`, `areas()`, `free_areas()`, `order_of(area)`, `drop_position(order)`, `pick_pallets(order)`, `docks()`,
`dock_of(area)`, `dock_queue(dock)`, `yard()`, `truck_position(order)`, `fleet_of(role)`, `free_vehicles(fleet)`, `dedication(agv)`,
`dedicated_to(truck)`, `start_node(agv, pick_up=)`, `distance(origin, destination, loaded=)`, `route_length(...)`, `storage(pallet)`,
`retrieval(order, sku)`. A `ShippingOrder` has `id`, `sequence`, `issue`, `appointment`, `deadline`, `release`, `composition`,
`quantity`, `residual(sku)`, `committed(sku)`, `area`, `dock`, `assignment`, `assigned_at`, `actual_arrival` (None until the
truck arrives), `truck`, `entered_at`, `loading_end`, `completed`, `open_column`, `pick_column`. A policy reads these queries and the
documented fields of what they return, nothing else: not `env`, not attributes reached through them, not a command
called outside an answer.

### Demand and the demand trace

```python
@dataclass(frozen=True)
class Order: sequence: int; issue: float; composition: tuple[tuple[str, int], ...]; appointment: float; deviation: float; deadline: float; profile: int | None = None
class DemandGenerator(Protocol): name: str; def next_order(self) -> Order | None   # may declare quantity: int
DemandFactory = Callable[[DemandContext], DemandGenerator]   # may define check(config); DemandContext: skus, Q, config, k, stream(name)
class DemandError(ValueError): generator, order, output, constraint   # not a RunFailure

@dataclass(frozen=True)
class DemandTrace:
    skus: tuple[str, ...]; orders: tuple[Order, ...]
    sha256: str  # "sha256:" + hex of to_bytes()
    def to_bytes(self) -> bytes: ...  # canonical JSON Lines: header, then one order per line
    @classmethod
    def from_bytes(cls, data: bytes) -> DemandTrace: ...  # ValueError naming the first non-canonical line
    @classmethod
    def read(cls, path) -> DemandTrace: ...
    def write(self, path) -> None: ...
    def until(self, horizon: float) -> DemandTrace: ...  # the orders issued before the horizon
```

With `env.artifacts_dir` set the plant writes the trace to `TRACE_FILE` (`demand-trace.jsonl`) as orders are issued. `check_order`
checks one order against the constraints every order must satisfy and returns the first one violated, or None.

### The built-in demand generator

```python
# a DemandFactory; .check(config) raises ConfigError
def builtin_demand(*, composer: Composer | None = None) -> BuiltinDemand: ...
# constructs and calibrates once
def prepare_demand(config: PlantConfig, *, composer: Composer | None = None) -> PreparedDemand: ...
# the sizer's exact pallet shares, None where there are none
def demand_shares(config: PlantConfig, *, composer: Composer | None = None) -> dict[str, Fraction] | None: ...


@dataclass(frozen=True)
class PreparedDemand:
    config: PlantConfig  # holds the profiles, construction and calibration, with origin "computed"
    report: DemandReport


@dataclass(frozen=True)
class DemandReport:
    expected: Summary
    ranking: tuple[tuple[str, str | None, float], ...]  # (SKU, class, expected share), decreasing
    notices: tuple[Problem, ...]
    warnings: tuple[Problem, ...]
    deviations: tuple[ShareDeviation, ...]
    construction: ConstructionRecord | None
    calibration: CalibrationRecord | None

    def versus(self, observed: Summary) -> tuple[dict, ...]: ...  # rows "sku", "class", "mono"
    def to_dict(self) -> dict: ...


class Composer(Protocol):
    identity: str  # identity and version equal the CustomComposer record's
    version: str

    # draws only from rng, the stream demand.composition; an optional attribute pallet_shares maps a SKU id to text
    def compose(
        self,
        *,
        skus: tuple[str, ...],
        Q: int,
        sequence: int,
        issue: float,
        parameters: Mapping[str, Any],
        rng: random.Random,
    ) -> Sequence[tuple[str, int]] | Mapping[str, int]: ...


def observed_summary(
    orders: Iterable[Order], skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary: ...
def expected_summary(profiles: Sequence[Profile], Q: int, skus: Sequence[SkuRecord], classes=None) -> Summary: ...


@dataclass(frozen=True)
class Summary:
    skus: tuple[SkuSummary, ...]
    mono_share: float
    class_shares: Mapping[str, float]
    orders: int | None
    notices: tuple[Problem, ...]


@dataclass(frozen=True)
class SkuSummary:
    sku: str
    sku_class: str | None
    share: float
    presence: float
    mean_when_present: float | None
    count: int | None


# profiles, record (ConstructionRecord), ranking, notices
def construct_profiles(config: PlantConfig) -> Construction: ...
# ConfigError: an unreachable target, no convergence
def calibrate(specs: Sequence[ProfileSpec], Q: int, settings: Profiles) -> CalibrationRecord: ...
# one value of a Dist from a stream; constant draws nothing
def sampler(dist: Dist, rng: random.Random) -> Callable[[], float]: ...
# floor(rng.random() * n): one draw also when n is 1
def index(rng: random.Random, n: int) -> int: ...
```

The generator draws, per order and in this order, the interarrival time (`demand.interarrival`), the composition (`demand.composition`:
a profile by its probability, then a Dirichlet-multinomial split of `Q` with the profile's concentration `alpha`) and the lead time and
deviation (`demand.lead_time`, `demand.deviation`); `appointment = issue + L`. Automatic profiles (`Profiles(profile_mode="automatic")`:
`profile_count`, `code_shares`, `pallet_shares`, `profiles_per_sku_min`, `profiles_per_sku_max`, `class_share_ratio`, `profile_seed`)
are constructed by `prepare_demand`, never at build time, and replications use the saved profiles; in simplified mode
`mono_sku_percentage` (45) calibrates every `alpha`, in advanced mode each profile gives its own. The draws are the methods of
`random.Random`: a seed's orders are equal across interpreters on one platform and are not guaranteed equal
across platforms; a `DemandTrace` is portable, and its hash is the identity of a demand.

### Reference policies

```python
# read-only: slot -> class name -> class; 18 policies in 9 slots
REFERENCE_POLICIES: Mapping[str, Mapping[str, type]]


# KeyError listing the slots, or the slot's names
def policy(slot: str, name: str, /, **params) -> object: ...
def plant_controller(
    *,
    area_assignment=None,
    storage=None,
    retrieval=None,
    missions_ab=None,
    missions_c=None,
    rest=None,
    charging=None,
    traffic=None,
    routing=None,
    uses_helpers: bool = True,
) -> PlantController: ...
```

A slot of `plant_controller` takes a registry name (built without parameters), an object (used as given) or `None` (empty: nothing is
filled by default, and `build_plant` raises `PreflightError`). A reference policy, or its class, given for another slot raises
`TypeError` naming its slot; a reference class for its own slot raises `TypeError` (give an instance or the name);
`OldestRequestNearestVehicle` with `uses_helpers=False` raises `ValueError`. The registry:

| Slot | Names |
|---|---|
| `area_assignment` | `AssignAtRelease` (first free area by (dock, area)), `AssignAtRetrievalStart(margin_factor=1, margin=0)` (the reference set's: assigns at `max(release, appointment - (T_B(q) + margin_factor x T_B(q) + margin))`, evaluated left to right, a nominal estimate and not a bound, to a free area of the dock with the fewest orders assigned and not departed) |
| `storage` | `RandomFreeSlot`, `RandomNearestSlot` (stream `policy.storage`) |
| `retrieval` | `RandomPallet` (stream `policy.retrieval`), `FifoPallet`, `NearestPallet`, `FarthestPallet` |
| `missions_ab` | `OldestRequestNearestVehicle` (one active mission per aisle and per row, oldest open request first, the aisle of a request passed over reserved for it) |
| `missions_c` | `ByAssignmentNearestVehicle` (one active mission per row) |
| `rest` | `NearestParking` (`StayInPlace` is not a named policy: a `Stay` on a service node is invalid under congestion) |
| `charging` | `ThresholdThenFull(threshold=0.2, until=1.0)`, `EnergyAware(until=1.0)` by name, which takes the reserve `build_plant` derives from the plant (the energy of `4 x (D + 2 x W)` m plus the truck's bed over `E_max`, refused with `ValueError` when not below `until`, with the bound's terms and the least `E_max` that passes; above half of `until` it warns with `BatteryWarning` before the build); `EnergyAware(reserve=0.0)` as an object keeps the class's reserve of 0 |
| `traffic` | `WaitOnly`, `StandardTrafficPolicy` |
| `routing` | `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter` |

A policy that draws draws from the stream `attach(rng)` gave it, one `random()` per question (`floor(u * n)`), and serves one plant only.
Ties are broken by an index (a vehicle's place in its fleet, a pallet's `view.ordinal`, a slot's order in the view), never by the text of
an id, except in the fleet layer's stock rest and charging slots, which use the vehicle's id text.

### KPIs

`PlantKPIs(plant)` is a `Collector` scoped to the coordinator: keys `coordinator/<name>`. `PlantCollectors(plant, fleets, traffic)`
is what `Plant.attach_kpis()` returns. Names: `planned_duration`, `observed_duration`, `orders_due`, `orders_due_completed`,
`orders_incomplete`, `orders_completed` (a plain count of the orders whose `loading_end` is in the window, whatever their deadline;
`orders_due_completed` counts the orders whose deadline is in it), `incomplete_share`, `lateness_mean`, `lateness_max`, `late_share`, `overdue_count`, `overdue_delay_mean`,
`overdue_delay_max`, `backlog_past_deadline`, `backlog_not_past_deadline`, `yard_wait_*` and `dock_stay_*` (`count`, `mean`,
`open_count`, `open_mean`), `truck_throughput`, `pallet_throughput`, `dock_utilization`, `rack_occupancy_mean`, `rack_occupancy_max`,
`rack_occupancy_relative`, `rack_free_mean`, `rack_reserved_mean`, `staging_pallets_mean`, `staging_assigned_share`,
`staging_assigned_empty_share`, `<area id>:pallets_mean`, `:assigned_share`, `:assigned_empty_share`, `pickup_wait_share`
and per line `<line id>:pickup_wait_share` (the share of the window in which a finished pallet waits on the line's stand
for its pick-up, and its mean over the lines), for `t` in `a`, `b`, `c`
`<t>_missions`, `<t>_mission_time_mean`, `<t>_active_time_mean`, `<t>_loaded_distance_mean`, `<t>_unloaded_distance_mean`,
`<t>_service_time_mean` (without the travel inside a truck), `<t>_open_missions`, `<t>_open_partial_mean`,
`operational_occupancy`, `productive_activity` and per fleet key `<key>:operational_occupancy`, `<key>:productive_activity`,
`traffic_wait_open_max` (the clipped age of the oldest traffic wait open at the window's end, 0 when none) and
`time_since_last_mission` (the window's end less the last mission concluded in the window, or the window's length:
a stuck wait to the horizon is not a failure, read such a replication before averaging it). A
mean over no observation is absent and its count is 0; after a failure the window is `[t_0, t_stop]`, and before the warm-up
ends every duration-based KPI is absent.

### Events

`order.issued`, `order.released`, `order.assigned`, `order.staged`, `order.loaded`, `order.completed`,
`batch.assigned`, `production.started`, `production.finished`, `batch.completed`, `column.opened`, `column.done`,
`area.freed`, `commitment.made`, `commitment.released`, `truck.yard_arrived`, `truck.admitted`, `dedication.started`,
`dedication.ended` (classes in `simulatte.intralogistics.plant.events`, exported by the package). The four production
events change the state of the `production_line` entity (`state`, `batch`, `since`, `until`). The plant's coordinator,
id `coordinator`, is of kind `plant_coordinator` (a `Coordinator` subclass of a kind of its own takes the request
events' touches of `coordinator` through `simulatte.entities.base_kinds`): besides the open transport `requests` it records `yard` (the
trucks waiting, each `{order, arrival}`), `orders` (the open orders by id, each with its `state`, times, `quantity`,
`staged`, `loaded`, `area`, `dock`, `truck`) and the counts `completed` and `completed_late` since the start of the
run. The order events, `area.freed`, `truck.yard_arrived` and `truck.admitted` change that state; `order.staged` and
`order.loaded` follow the `pallet.moved` of a drop-off for the order in its area and into its truck. Orders stay plain
objects.
