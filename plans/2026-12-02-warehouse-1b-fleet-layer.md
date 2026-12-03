# Warehouse plan 1, part B: the fleet layer — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design. No task is implemented yet.

**Goal:** Pallets in positions, `Buffer`, holders whose services run in phases, missions, `Fleet` with its validated
commands and its rules hook, `MissionExecutor`, parking and charging places that are reserved, occupied and released
(with a queue at a full station and the pre-emption of rest and make-way moves), one `Coordinator` per environment
with its decision round and its hooks, the `Controller` with the dispatch, rest and charging slots, the read-only view
and the stock slot implementations, all built beside `FleetCoordinator` and tested alone.

**Architecture:** New modules `pallet.py`, `buffer.py`, `mission.py`, `control.py`, `view.py`, `coordinator.py`; the
new `Fleet` is added to `fleet.py` next to `FleetCoordinator` (which part C deletes); the stock slots are added to
`policies.py` next to the old strategies. `MissionExecutor` is the `TravelHost` of part A for its fleet. The
coordinator registers its round with `env.at_settle`; commands can also be called directly and are validated the same
way (W25). Parking areas and charging stations gain places beside their old interface, which `FleetCoordinator` keeps
until part C, Task 18. Nothing in this part changes how `FleetCoordinator` behaves, apart from what Task 9 lists (idle
power that drains in `CHARGING_WAIT`, the idle disposition of `CHARGING_WAIT`, the battery guards in `travel.py`, the
refusal of a vehicle type without a battery).

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md), W4 to W8, W14, W16,
W23, W25 to W29, W40 to W42, W46 to W49, W54, W56, §5.1 to §5.5, §5.7, §5.9; the rules of the
[companion](../specs/2026-12-02-plant-warehouse-model.md) that hold whatever the plant's numbers: K-04 and T-06 (the
shape of a service), F-13 to F-16, E-04 to E-08. Read the design whole and those rules before any task.

**Follows:** [part A, groundwork](2026-12-02-warehouse-1a-groundwork.md). **Followed by:**
[part C, migration and removal](2026-12-02-warehouse-1c-migration.md).

## Global Constraints

All constraints of part A hold. In addition:

- Pallets, positions, missions and transport requests are plain objects with ids, not registry entities (W14):
  `pallet-<n>`, `mission-<n>` and `request-<n>` count from 0 per environment; a position's id is
  `"<holder id>/<index>"`, index from 0. What happens to them is recorded as events and in the state of the holders,
  the vehicles and the coordinator.
- A command validates completely before it changes anything; on a failed check nothing changes and
  `InvalidDecision(rule, message)` is raised with one of the rule names of Task 10. Called by user code, the
  exception propagates; applied by the round, it becomes `RunFailure("invalid_decision")`.
- The fleet takes no decision: it never chooses a vehicle, a charger, a parking area, a position or a moment. The
  fixed rules it applies are those written in the Interfaces blocks below.
- Conservation at every event: each pallet created and not removed is at exactly one position or on exactly one
  vehicle; a position holds at most one pallet; every reservation has a live mission as its owner.
- The new event types of this part are emitted only by the new layer; the old layer's events stay until part C.
- The extension points of this part are named in its tasks with the later task that fills them: holders' services,
  locks, approaches and lanes (plan 2, Tasks 24 to 26 and 28), `MissionRules` and the coordinator's hooks (plan 3,
  Tasks 40 to 44), triggers and rule names added by later layers (`register_rules`, any `StrEnum` trigger). A later
  plan fills them without changing a signature defined here.

## Review Focus

1. A mission revoked in the same round in which it was confirmed, and a pallet replaced twice before its mission
   starts: both reservations must go back exactly, with one `position.released` each, and the queue chain must stay
   linked. Test in Task 9.
2. A slot that returns the same decision again after it was applied (a stale view in user code): the second one fails
   validation and the run fails with `invalid_decision` naming the slot and the rule, not a silent double booking.
   Test in Task 10.
3. A source buffer whose last pallet of a SKU is requested twice at the same instant: the second request must see no
   available pallet, and the refill after the pick-up must make one available again. Test in Task 8.
4. A vehicle that gives up its unloaded travel at the instant its battery would be checked by `ThresholdThenFull`: the
   mission returns to the head of the queue, the charging slot is asked before it restarts, and a charge decided then
   keeps the mission confirmed. Test in Task 11.
5. A request whose destination is a buffer with no free position: it stays open, dispatch skips it, and it is served
   at the round raised by the freeing of a position. Test in Task 11.
6. A vehicle whose charge has ended and that has not left the station: a new mission is refused, its queued mission
   starts, and its departure gives the place to the oldest request at the same instant, interrupting that vehicle's
   rest move at the stop node the fleet predicted. Test in Task 9.
7. `ThresholdThenFull(threshold=1.0)` with a full battery, and a vehicle queued at a full station raised idle: no
   `Charge` is answered and the run does not fail. Test in Task 11.

## Sequence and gates

Tasks run in order. Task 9 and Task 10 are the difficult ones and should go to the most capable implementer; Task 8
is routine. Each task ends with the full suite; Task 9 also runs the overhead gate (the service events are behind
`env.wants`). Gate after Task 11: the new layer runs, on the builder's five-node
line built by hand in a test, three transports with the conclusion times that the old layer gives for three orders
(Task 11), and one review of the part against §5.1 to §5.5 and W25 to W29, checking in particular that no path of the
new layer reads a private member of another object and that every reservation has an owner at every event.

---

### Task 8 — Pallets, positions, holders and `Buffer` (W4, W14, W23, W46, §5.1, §5.2)

**Create:** `src/simulatte/intralogistics/pallet.py`, `src/simulatte/intralogistics/buffer.py`,
`tests/intralogistics/test_pallets.py`, `tests/intralogistics/test_buffer.py`,
`tests/intralogistics/pallet_support.py` (`PalletInvariants(env)`: after every event, conservation, one pallet per
position, every reservation owned by a live mission).
**Modify:** `src/simulatte/intralogistics/events.py`, `src/simulatte/layout/kinds.py` (`buffer: beside`),
`src/simulatte/layout/types.py` (`placement_defaults("buffer")` as for a facility), `__init__.py`.

**Interfaces (produces):**

```python
# pallet.py
Operation = Literal["pick_up", "drop_off"]

class PositionState(Enum):
    FREE = "free"; RESERVED = "reserved"; OCCUPIED = "occupied"

class Pallet:
    id: str; sku: SKU; created_at: float; tags: FrozenMap
    @property
    def holder(self) -> Position | AGV | None: ...          # None once removed
    @property
    def request(self) -> TransportRequest | None: ...       # its open transport request (set by the coordinator)

class Position:
    id: str; holder: Holder; index: int
    @property
    def node(self) -> Node: ...                             # the service node; LayoutNotReady until bound
    @property
    def state(self) -> PositionState: ...
    @property
    def pallet(self) -> Pallet | None: ...
    @property
    def reserved_by(self) -> Mission | None: ...            # the mission bringing a pallet
    @property
    def exit_reserved_by(self) -> Mission | None: ...       # the mission that will take the pallet
    def reserve(self, mission: Mission) -> None: ...        # FREE -> RESERVED; else ValueError
    def release(self, mission: Mission, reason: str) -> None: ...       # RESERVED -> FREE, owner only
    def reserve_exit(self, mission: Mission) -> None: ...   # OCCUPIED without exit reservation; else ValueError
    def release_exit(self, mission: Mission, reason: str) -> None: ...  # owner only
    # library use: _place(pallet) at the end of a drop-off (RESERVED -> OCCUPIED, the reservation ends with
    # reason "arrived"); _take() -> Pallet at the end of a pick-up (OCCUPIED -> FREE, the exit reservation ends
    # with reason "departed")

@dataclass(frozen=True)
class Phase:
    name: str                  # "lift", "descent", "travel_in", "travel_out", or a holder's own
    duration: float            # finite, >= 0
    distance: float = 0.0      # metres travelled inside the holder during the phase, drained at its end
    loaded: bool = False       # whether the pallet is on board during the phase (the load weight of the drain)

@dataclass(frozen=True)
class Service:
    extra: float = 0.0         # the holder's time added to the vehicle's base time, in one timeout
    before: Phase | None = None   # before the base time (lift, travel into a truck)
    after: Phase | None = None    # after the physical event, same mission state (descent)
    leave: Phase | None = None    # after the physical event, in LEAVING; a drop-off only

class Holder:                                               # base of holder entities
    positions: tuple[Position, ...]
    def service_nodes(self) -> frozenset[Node]: ...
    def free_positions(self) -> tuple[Position, ...]: ...   # FREE, in index order
    def pallets(self, sku: SKU | None = None) -> tuple[Pallet, ...]: ...   # held now, index order
    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None: ...  # a rule name
    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service: ...
        # called once when the service starts; draws the holder's random times; default Service()
    def service_time(self, agv_type: AGVType, position: Position, operation: Operation, *,
                     load_weight: float = 0.0) -> float: ...
        # the holder's own time for that service at a full battery, without the vehicle's base time; draws nothing
    def service_lock(self, position: Position) -> simpy.Resource | None: ...   # an exclusive service; default None
    def approach(self, position: Position, operation: Operation) -> tuple[Node, ...]: ...
        # the fixed path from the node where the router hands over to position.node, both included; default ()
    def lanes(self) -> tuple[Lane, ...]: ...                # the holder's lanes; default (); Lane is plan 2's
    def picked_up(self, position: Position, pallet: Pallet) -> None: ...   # hook after the position changed
    def dropped_off(self, position: Position, pallet: Pallet) -> None: ...
    # library use: _begin_service(position, agv, mission, operation) and _end_service(...) keep the holder's
    # service state and emit the service events of Task 9

def create_pallet(position: Position, sku: SKU, *, tags: Mapping[str, Any] | None = None) -> Pallet: ...
def remove_pallet(pallet: Pallet) -> None: ...
def live_pallets(env: Environment) -> tuple[Pallet, ...]: ...    # created and not removed, in creation order

# buffer.py
class Buffer(Holder, Entity, kind="buffer"):
    def __init__(self, *, env: Environment, name: str, node: NodeRef | PortRef, capacity: int,
                 source: Sequence[SKU] = (), sink: bool = False, initial: Mapping[SKU, int] | None = None,
                 pick_time: SamplerDescription[float] | float | Callable[[Pallet], float] = 0.0,
                 put_time: SamplerDescription[float] | float | Callable[[Pallet], float] = 0.0,
                 label: str | None = None) -> None: ...
    node: Node                    # property, pending until bound; readonly
    capacity: int
    def available(self, sku: SKU) -> Pallet | None: ...
        # the first pallet of `sku` in index order with no exit reservation and no open request
```

Rules fixed here. `capacity` is an int of at least 1 (`ValueError`); `source` excludes `sink` and `initial`; the sum
of `initial` is at most `capacity`. Initial pallets are created by the constructor, before activation: `initial` in
mapping order from position 0; with `source`, every position, position `k` with `source[k % len(source)]`. A source
refills a position at the end of each pick-up with a new pallet of the same SKU (`pallet.created` after the
`pallet.moved` of the pick-up). A sink removes a pallet at the end of its drop-off (`pallet.removed` after the
`pallet.moved`), so its position is free again at that instant. `pick_time` and `put_time` are bound with
`env.bind(kind="contextual")` to the streams `<id>/pick` and `<id>/put` and called with the pallet.
`Buffer.service` returns `Service(extra=<the pick or put draw>)`; `Buffer.service_time` returns the time when
`pick_time` or `put_time` is a number and raises `TypeError` for a sampled or callable one. `check_reachable` returns
None, `approach` and `lanes` return `()`, and `service_lock` returns None for a buffer. `service_nodes()` is `{node}`
(a buffer's node is a service node, W56). `Phase` raises `ValueError` for a negative or non-finite duration or
distance and for a positive distance with duration 0.

Extension points of `Holder`, filled by plan 2: `service` with phases and `service_lock` (racks, Task 24; trucks, Task
28), `check_reachable`, `approach` and `lanes` (staging areas, Task 25; the composed routes of Task 26).

Recorded state of `buffer`: `pallets` (map position id → pallet id), `skus` (map position id → SKU id), `reserved`
(map position id → mission id), `exits` (map position id → mission id), `capacity` (int, a constant).

Events (all `@event_type` in `events.py`; `touches` as written):

```python
@event_type("pallet.created", touches={"buffer": ("pallets", "skus")})
class PalletCreated(DomainEvent): pallet: str; sku: str; holder: str; position: str; tags: FrozenMap
@event_type("pallet.moved", touches={"buffer": ("pallets", "skus"), "agv": ("pallet",)})
class PalletMoved(DomainEvent): pallet: str; source: str; target: str   # a position id or a vehicle id each
@event_type("pallet.removed", touches={"buffer": ("pallets", "skus")})
class PalletRemoved(DomainEvent): pallet: str; holder: str; position: str
@event_type("position.reserved", touches={"buffer": ("reserved", "exits")})
class PositionReserved(DomainEvent): holder: str; position: str; mission: str; exit: bool
@event_type("position.released", touches={"buffer": ("reserved", "exits")})
class PositionReleased(DomainEvent): holder: str; position: str; mission: str; exit: bool; reason: str
    # reason: "arrived" | "departed" | "revoked" | "replaced"
```

Each later holder kind adds its kind and fields to the `touches` of these events in the task that creates it (plan 2,
Tasks 23 to 25 and 28).

The `agv` state gains `pallet: str | None` here (set by `pallet.moved`), next to the old `load`, which part C removes.

- [ ] Tests (`test_pallets.py`): ids and creation order; `create_pallet` on an occupied position raises; reserve and
  release by the owner only, in every illegal state `ValueError` with the position id; `_take` and `_place` move the
  pallet and end the reservations with the reasons above; `PalletInvariants` holds and `FullReplay` equals live
  state through a scripted sequence; `live_pallets` after a removal; `Phase` with a negative, NaN or infinite
  duration or distance, and with distance 1.0 and duration 0, raises; the `Holder` defaults (`Service()`, no lock,
  `()` approach and lanes).
- [ ] Tests (`test_buffer.py`): source of `(A, B)` with capacity 3 holds `A, B, A`; `available(A)` is position 0, then
  position 2 after position 0 gets an exit reservation, then None after both; a refill after a pick-up creates a new
  pallet at the same position and makes it available (Review Focus 3); a sink frees its position at the end of the
  drop-off; `initial={A: 2}`; the streams `WH/pick` and `WH/put` (same seed, same draws); `service` returns the draw
  as `extra`; `service_time` of a constant time, and `TypeError` for a sampled one; each invalid constructor
  argument raises `ValueError`; a buffer bound from `layout.node("X")` reports `node.id == "X"` after `prepare()` and
  `LayoutNotReady` before; it is placed beside its node like a facility (`placement_defaults`), its bundle named
  `layered-v2`.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(intralogistics): pallets, positions and buffers`.

### Task 9 — Missions, `Fleet`, `MissionExecutor`, phased services and places (W25, W28, W29, W41, W42, W46 to W49)

**Create:** `src/simulatte/intralogistics/mission.py`, `tests/intralogistics/test_missions.py`,
`tests/intralogistics/test_fleet_commands.py`, `tests/intralogistics/test_services.py`,
`tests/intralogistics/test_places.py`. **Modify:** `src/simulatte/intralogistics/fleet.py` (add `Fleet` and
`MissionRules`; the fleet schema as a module-level constant; `FleetCoordinator` refuses a type without a battery),
`agv.py` (`_UNPOWERED` without `CHARGING_WAIT`, the `idle_power` docstring, `battery_level_now`, `accrue_idle_power` and
the state's `battery` and `battery_capacity` fields for a vehicle without a battery; `AGV.fleet` typed for both fleet
classes), `events.py` (`agv.move_ended.battery` becomes `float | None`, null without a battery; `agv.battery_changed` is
never emitted for such a vehicle), `travel.py` (`stop_node`, which needs a record of the trip in progress per vehicle:
the executor keeps none today; the unguarded reads of `agv.battery` in `_rest_plan`, `_limits`, `_run_plan`, `_move`,
`_end_segment` and `_check_stall_energy` (stage 1's fix of B1), with a level of 1.0 for the speed profile and no drain
when `agv.battery is None`; `_OWN_REASONS`, which today reports only `make_way` and `clear_node` as the reason of
`agv.routed`, gains `rest` and `charging`), `routing.py` (`FastestRouter`'s time key reads `agv.battery.capacity`: level
1.0 without a battery), `parking.py`, `charging.py`, `traffic.py` (`_DISPOSITIONS`; the `register_fleet` protocol typed
for both fleet classes) and `reservation.py` (`register_fleet` reads `fleet.vehicles`, which `FleetCoordinator` already
has, in place of `fleet.fleet`; the make-way callback, Task 10), `__init__.py`; regenerated: the generated trace and map
fixtures whose recorded parking or charging state changes (`tests/fixtures/traces/generate.py`,
`generate_map_frames.py`), each listed in the acceptance file.

**Interfaces (produces):**

```python
# mission.py
class MissionState(Enum):
    CONFIRMED = "confirmed"; UNLOADED_TRAVEL = "unloaded_travel"; PICKING_UP = "picking_up"
    LOADED_TRAVEL = "loaded_travel"; DROPPING_OFF = "dropping_off"; LEAVING = "leaving"
    CONCLUDED = "concluded"; REVOKED = "revoked"

class Mission:
    id: str; fleet: Fleet; agv: AGV; pallet: Pallet; destination: Position
    origin: Position                       # the pallet's position at confirmation or at the last replacement
    after: Mission | None                  # the mission it follows in the vehicle's queue
    request: TransportRequest | None
    state: MissionState
    confirmed_at: float; started_at: float | None; picked_up_at: float | None
    dropped_off_at: float | None; concluded_at: float | None
    give_ups: int

class MissionExecutor:                     # the TravelHost of its fleet
    def __init__(self, fleet: Fleet) -> None: ...
    fleet: Fleet
    travels: TravelExecutor
    def start(self, mission: Mission) -> None: ...
    def move(self, agv: AGV, target: Node, purpose: SendPurpose) -> None: ...
    def charge(self, agv: AGV, station: ChargingStation, until: float) -> None: ...
    # TravelHost members: env, graph, router, traffic_controller, lookahead_margin, parking_areas,
    # service_nodes, lane_nodes, head, departed, may_give_up, give_ups

# travel.py
class TravelExecutor:
    def stop_node(self, agv: AGV) -> Node: ...      # where an interrupt now would bring agv to rest (F-14)

# agv.py
@dataclass(frozen=True)
class LiftSpeeds:
    up_loaded: float; up_unloaded: float; down_loaded: float; down_unloaded: float   # m/s, finite and > 0

class AGVType:                             # gains, keyword-only
    compatible: Callable[[Pallet | Position], bool]   # default: always
    battery_capacity: float | None                    # None switches the battery off (W41)
    lift: LiftSpeeds | None = None                    # None: the type cannot lift; read by plan 2's Rack (Task 24)

# fleet.py
SendPurpose = Literal["rest", "make_way", "charging"]

class MissionRules:                        # the hook of a layer above (W49); every method a no-op by default
    def check_assign(self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV,
                     after: Mission | None) -> str | None: ...
    def check_revoke(self, mission: Mission) -> str | None: ...
    def check_replace(self, mission: Mission, pallet: Pallet) -> str | None: ...
    def check_charge(self, agv: AGV, station: ChargingStation) -> str | None: ...
    def confirmed(self, mission: Mission) -> None: ...
    def revoked(self, mission: Mission) -> None: ...
    def replaced(self, mission: Mission, previous: Pallet) -> None: ...
    def charging(self, agv: AGV) -> None: ...          # before the charge's own reservation or request
    def concluded(self, mission: Mission) -> None: ...  # after mission.concluded
    def departed(self, agv: AGV, node: Node) -> None: ...  # after the fleet's own handling of TravelHost.departed

class Fleet(Entity, kind="fleet"):
    def __init__(self, *, env: Environment, graph: GraphRef, vehicles: Sequence[AGV],
                 parking_areas: Sequence[ParkingArea] = (), charging_stations: Sequence[ChargingStation] = (),
                 traffic_controller: TrafficController | None = None, router: Router | None = None,
                 lookahead_margin: float = 0.0, rules: MissionRules | None = None, name: str | None = None,
                 label: str | None = None) -> None: ...
    vehicles: tuple[AGV, ...]; parking_areas: tuple[ParkingArea, ...]
    charging_stations: tuple[ChargingStation, ...]; traffic_controller: TrafficController; router: Router
    graph: LayoutGraph; lookahead_margin: float; executor: MissionExecutor; rules: MissionRules
    coordinator: Coordinator | None        # set by Coordinator()
    def assign(self, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None = None) -> Mission: ...
    def revoke(self, mission: Mission) -> None: ...
    def replace_pallet(self, mission: Mission, pallet: Pallet) -> None: ...
    def send(self, agv: AGV, target: Node | ParkingArea | ChargingStation, purpose: SendPurpose) -> None: ...
    def charge(self, agv: AGV, station: ChargingStation, until: float = 1.0) -> None: ...
    def current(self, agv: AGV) -> Mission | None: ...      # the mission in progress
    def queue(self, agv: AGV) -> tuple[Mission, ...]: ...   # confirmed, not started, in order
    def busy(self, agv: AGV) -> bool: ...                   # a mission in progress, a send move, or a charge
    def moving(self, agv: AGV) -> bool: ...                 # a rest or make-way move in progress
    def start_node(self, agv: AGV) -> Node: ...             # executor.travels.stop_node when moving, else its node
    def charging(self, agv: AGV) -> bool: ...               # from charge() until it departs the station's node
    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool: ...
        # the reservation controller's call: coordinator.make_way(...) (Task 10); False without a coordinator
    @property
    def service_nodes(self) -> frozenset[Node]: ...
        # its stations' nodes and the service_nodes() of every entity of the environment that defines it (holders;
        # plan 2's Dock, whose trucks arrive after activation), computed at activation

# parking.py
class ParkingArea(Entity, kind="parking_area"):
    capacity: int
    @property
    def available(self) -> int: ...                 # capacity - len(parked) - len(reserved)
    @property
    def parked(self) -> tuple[AGV, ...]: ...        # in order of arrival
    @property
    def reserved(self) -> tuple[AGV, ...]: ...      # in order of reservation
    def reserve(self, agv: AGV) -> None: ...        # ValueError when none is available or agv holds one here
    def arrive(self, agv: AGV) -> None: ...         # reserved -> parked; before activation, a vehicle on the node
    def leave(self, agv: AGV) -> None: ...          # parked -> gone
    def release(self, agv: AGV, reason: Literal["preempted", "stopped"]) -> None: ...   # reserved -> gone
    # enter (a process) and available_capacity stay for FleetCoordinator until Task 18

# charging.py
class ChargingStation(Entity, kind="charging_station"):
    n_slots: int                                     # the number of places
    @property
    def available(self) -> int: ...                  # n_slots - len(occupants) - len(reserved)
    @property
    def occupants(self) -> tuple[AGV, ...]: ...
    @property
    def reserved(self) -> tuple[AGV, ...]: ...
    @property
    def queue(self) -> tuple[AGV, ...]: ...          # requests, oldest first
    def reserve(self, agv: AGV) -> None: ...
    def request(self, agv: AGV, until: float) -> None: ...
    def arrive(self, agv: AGV) -> None: ...          # reserved -> occupant
    def leave(self, agv: AGV) -> AGV | None: ...     # frees the place; the oldest request gets it; its vehicle
    def recharge(self, agv: AGV, target_pct: float = 1.0) -> ProcessGenerator: ...
        # the new layer calls it for an occupant only; FleetCoordinator keeps Task 7's recharge(on_granted=) and its
        # slot wait until Task 18

@dataclass(frozen=True)
class StationUse:                                    # View.station_use (Task 10)
    occupied: int; reserved: int; queued: int; places: int
```

`AGVType` gains `compatible`, `battery_capacity` and `lift`: `battery_capacity=None` switches the battery off
(`agv.battery is None`, nothing drains, the `battery` and `battery_capacity` fields of the state are null, `charge`
raises `InvalidDecision("no_battery")`); `LiftSpeeds` raises `ValueError` for a speed that is not finite and positive.
The old `compatibility_fn`, capacities and thresholds stay for the old layer until Task 18; `FleetCoordinator`
refuses (`ValueError` at construction) a vehicle type with `battery_capacity=None`, since its dispatch, low-battery
check and charging read `agv.battery` (`fleet.py`). A fleet's vehicles share
one `AGVType` (`ValueError` otherwise, W29). The `agv` state gains `mission` (map: `id`, `pallet`, `origin`,
`destination`, `state`; null without a current mission) and `queue` (list of mission ids). This task fills the
`mission` field of the depletion diagnosis of Task 5 from the vehicle's current mission.

`Fleet` beside `FleetCoordinator` (stage 1 review, points 1 and 7). Both are of kind `fleet`, and `entities.py` refuses
a second state schema for a kind at class creation; a temporary kind for either class would break the deltas of the
traffic events, which touch the kind `fleet` (`waits`, `stuck_waits`, `deadlocks`) through `count_traffic`. Until part
C, Task 18, both classes use one module-level `StateSchema` constant of `fleet.py` (today's schema of
`FleetCoordinator`, moved out of the class): `pending`, always empty for a `Fleet`, and the three counters. Task 18
gives `Fleet` its own schema, the three counters without `pending`, and regenerates what records it.
`ComponentKind("fleet", graph=True)` is registered already and fits both. `Fleet` sets `agv.fleet` on its vehicles and
offers what the code reads of `agv.fleet` and of a registered fleet today: `id` and `_count_traffic(counter)`
(`count_traffic`, with `FleetCoordinator`'s contract); `traffic_controller`, whose `ledger` `AGV._depleted` reads for
the diagnosis; `env` and `graph`, which `register_fleet` reads (`FreeFlowController` compares `fleet.env.layout`; the
traffic view returns `fleet.graph`); `vehicles`, which `ReservationController.register_fleet` reads; `parking_areas`
with `.node` and `.capacity` and `charging_stations` with `.node` and `.n_slots`, which the controller reads for its
facilities; and `make_way`, which the controller calls for an idle blocker.

Validation, in this order, with the rule each failure raises:

- `assign`: vehicle of this fleet (`unknown_vehicle`); pallet at a position (`pallet_not_at_position`); no exit
  reservation on it (`pallet_taken`); destination not its position (`same_position`); the destination's holder live
  (`holder_retired`); destination `FREE` (`destination_not_free`); `compatible(pallet)` and `compatible(destination)`
  (`incompatible`); not `charging(agv)` (`vehicle_charging`); with `after=None`, an empty queue and not `busy` unless
  `moving` (`vehicle_busy`; a moving vehicle is pre-empted, W47), else `after` is the last mission of the queue, or
  the current one when the queue is empty, and is neither concluded nor revoked (`queue_order`); the holders'
  `check_reachable` (their rule); `rules.check_assign` (its rule); a route from `start_node(agv)`, or from
  `after.destination.node`, to the origin node, and from the origin node to the destination node (`unreachable`).
- `revoke`: mission of this fleet (`unknown_mission`) in `CONFIRMED` (`mission_started`); `rules.check_revoke`.
- `replace_pallet`: as `revoke`; then the pallet checks of `assign`, `rules.check_replace` and the routes from the
  mission's start node.
- `send`: vehicle of this fleet; not `busy` and an empty queue (`vehicle_busy`; a vehicle whose charge request is
  queued and that is not travelling is not busy for purposes `rest` and `make_way`); target not its node
  (`same_node`); a parking area with an available place, counting reservations (`parking_full`); a route
  (`unreachable`); with purpose `rest`, a target that is a service node and not a parking area's node
  (`target_is_service_node`).
- `charge`: vehicle of this fleet; battery present (`no_battery`); not `busy` unless `moving` (`vehicle_busy`); not
  charging or queued (`vehicle_charging`); station of this fleet (`unknown_station`); `0 < until <= 1`
  (`invalid_level`); level now below `until * capacity` (`level_reached`); `rules.check_charge`; a route from
  `start_node(agv)` (`unreachable`).

**Open, waits for Davide's ruling (Open 2 of the stage 1 review):** may a vehicle in the retry delay of a give-up
(`TRAFFIC_WAIT`, its mission back at the head of its queue) be moved out of the way? As written, `send` refuses it
(`vehicle_busy`, the queue is not empty), so a head-on pair that 0.18.0 resolved by moving the idle vehicle may
deadlock again after each delay until `max_give_ups`, and then fail the run. The review asks for the ruling before
this task. Until it is given, the implementer builds the rest of the task, leaves unwritten the `vehicle_busy` rule
of `send` for a vehicle in its retry delay and every test that depends on the answer, and asks (execution file, "When
the maintainer is needed").

Applying: `assign` reserves the pallet's exit and the destination, links the queue, emits `mission.confirmed` with
the two `position.reserved`, and calls `rules.confirmed`; without a coordinator a mission with an idle vehicle starts
at once, with one the vehicle is marked ready and `VEHICLE_READY` is raised (Task 10 starts it at the end of the
round). `revoke` releases both reservations (`revoked`), relinks a follower to the revoked mission's predecessor,
emits `mission.revoked` and calls `rules.revoked`. `replace_pallet` swaps the exit reservation (`replaced`) and calls
`rules.replaced`. Pre-emption (W47, companion F-14): `assign` and `charge` applied to a `moving` vehicle interrupt the
move at once, release its parking reservation with `preempted` (`PLACE_FREED`), and start the mission or the charge
travel when the vehicle is at rest on `stop_node`, where the distance, time and energy of the move stay counted;
`send` to a moving vehicle stays refused. `View.idle_vehicles` keeps its meaning (moving vehicles are not idle), so
the stock slots of Task 11 never pre-empt. `MissionRules` is an extension point: the default does nothing, and plan 3
(Tasks 41 to 44) gives the plant's fleets the plant's rules. Every `TravelHost.departed` of a fleet's vehicle ends
with `rules.departed(agv, node)`, whatever the node, after the fleet's own handling of it (a parking or station
place); plan 3, Task 42 raises `ROW_LEFT` from it (W59).

Places (W48, companion E-05 to E-07, F-16). `send` to a parking area reserves a place at the decision
(`parking.reserved`); arrival on its node makes it parked (`parking.entered`); departure from that node
(`TravelHost.departed`) frees it (`parking.left`, `PLACE_FREED`); a move that ends elsewhere (a give-up) releases it
with `stopped`. `arrive` before activation records a vehicle that starts on the area's node; nothing calls it by itself
(plan 3's builder does). Applying `charge`: `rules.charging` first; then with a place available it is reserved
(`charging.reserved`) and the vehicle travels from `start_node`; on arrival it occupies the place (`charging.started`),
charges in `CHARGING` until `until`, emits `charging.ended`, and is `IDLE` on the station's node with `VEHICLE_IDLE`, or
ready with a queued mission. With no place available the request is queued (`charging.requested`), nothing is reserved,
and the vehicle is in `CHARGING_WAIT` whenever it is not travelling; `VEHICLE_IDLE` is raised for it so that the rest
slot may move it. Idle power drains in `CHARGING_WAIT` (stage 1 review, point 4): a queued vehicle may stand anywhere
for any time, so `_UNPOWERED` (`agv.py`) holds `CHARGING` alone, and the `idle_power` docstring and `battery_level_now`
say that only `CHARGING` stops the drain. A test of the old layer whose level changes by it (a vehicle with idle power
waiting for a station's slot under `FleetCoordinator`) is listed in the acceptance file with this cause. When a vehicle
departs a station's node, `leave` frees its place (`charging.left`, `PLACE_FREED`); the oldest request then gets the
place reserved (`charging.reserved` with `from_queue`) and its charge travel starts at that instant, pre-empting a move.
`Fleet.charging(agv)` is true from the `charge` call until the vehicle departs the station's node, so a vehicle sent to
charge receives no mission until it has left the station (F-15); a mission queued before the charge starts when the
charge ends, and its departure frees the place. `CHARGING_WAIT` maps to the idle disposition, so that a queued vehicle
can be asked to make way (the old coordinator refuses make-way to any vehicle that is not `IDLE`; a test of the old
layer whose count of stuck waits changes by it is listed in the acceptance file with this cause). `FleetCoordinator`
keeps `enter`, `available_capacity` and `recharge(on_granted=)` until Task 18, written over the places (its slot taken
at once is a reservation and an arrival). Recorded state of `parking_area`: `parked`, `reserved`, `capacity`; of
`charging_station`: `slots_in_use` (vehicles on their places, charging or not), `reserved`, `queue`, `swap_pool`,
`slots`.

The mission process (`MissionExecutor.start`), fixed: `UNLOADED_TRAVEL` (vehicle `UNLOADED_TRAVEL`) to the origin's
node, unloaded, with `tail=origin.holder.approach(origin, "pick_up")`; the pick-up service; `LOADED_TRAVEL` (vehicle
`LOADED_TRAVEL`, `loaded=True`) with `tail=destination.holder.approach(destination, "drop_off")`; the drop-off
service; `CONCLUDED`. Every travel takes `head(agv)` as it starts; both are empty in plan 1 (plan 2, Task 26). A
service, fixed (W46): (1) when `service_lock(position)` gives a lock it is requested; until it is granted the
vehicle is `OPERATIONAL_WAIT` and the mission keeps its travel state; (2) the mission enters `PICKING_UP` or
`DROPPING_OFF` and the vehicle `SERVICE`; (3) `holder.service(...)` is called, then the vehicle's base time is drawn
(`sample_load_time` for a pick-up, `sample_unload_time` for a drop-off), in that order; (4) `before`: one timeout,
then its distance drained; (5) one timeout of `service.extra + base`, summed in that order; (6) the physical event:
`origin._take()`, the pallet on the vehicle (`pallet.moved`), `holder.picked_up`; or `destination._place(pallet)`,
`holder.dropped_off`; (7) `after`: one timeout, then drained; (8) `leave`: the mission enters `LEAVING`, one timeout,
then drained; (9) the lock is released. A phase of duration 0 schedules no timeout and emits no `service.phase`. The
service events are emitted only for a service that has a phase or a lock: `service.started` after step 2,
`service.phase` at the start of every phase with a positive duration and of the base time, `service.ended` before
the lock's release; a service of base time only emits none. A drain is `agv._consume(battery.estimate_energy(distance,
load_weight, distance / duration), "service", purpose="service", distance=distance)` with the pallet's load weight
when `loaded`; nothing with the battery switched off. A `leave` returned for a pick-up raises `ValueError` naming the
holder. Each change of mission state emits `mission.state_changed`; the start emits `mission.started`, the end
`mission.concluded`, then `rules.concluded` is called.

A travel that gives up (unloaded only; `may_give_up` is false whenever the vehicle carries a pallet and for a charge's
travel never) returns the mission to `CONFIRMED` at the head of the queue (`mission.state_changed` with reason
`gave_up`), counts `give_ups`, leaves the vehicle in `TRAFFIC_WAIT` where it stopped (companion M-10; with no open wait
its disposition is idle, Task 7), raises `MISSION_RETURNED`, and after `retry_after` makes it `IDLE` and raises
`VEHICLE_READY`; a revocation or reassignment of the mission meanwhile makes it `IDLE` at once. Without a coordinator it
restarts after the delay. When the travel returns `GAVE_UP` the controller has already restored the vehicle's travel
state, so the mission executor enters the delay with `agv.transition_to(TRAFFIC_WAIT)`; the travel executor's
`_enter_traffic_wait` is for a wait with a pending request, not for the delay (stage 1 review, point 6). Under
`StandardTrafficPolicy` a member whose `give_ups` reached `max_give_ups` is offered nothing once its resolutions are
also at `max_resolutions`, so a pair that keeps meeting ends in `RunFailure(deadlock)` at that bound. A router that
returns no route for a validated travel raises `ValueError` naming the router (W42). At the end of a mission the vehicle
becomes `IDLE`; with a queued mission it is marked ready (`VEHICLE_READY`), otherwise `VEHICLE_IDLE` is raised; without
a coordinator the next mission starts at once and `traffic_controller.idle(agv)` is called for an idle vehicle. `move`:
`UNLOADED_TRAVEL` with the purpose, then `IDLE` and `VEHICLE_IDLE`; a give-up ends the move where it stopped.

Failures in the processes of this part (part A's R2, and stage 1's fixes of I1 to I3; review, point 8). Library code
of this part fails a run only through `fail(env, kind, ...)`, never by raising `RunFailure` itself, and catches neither
`RunFailure` nor `Exception`. The `finally` blocks of the mission, move and charge processes read `env.failure` and,
when it is set, release nothing and emit nothing, so that the state stays as it was at the failure instant. The
environment reports every `RunFailure` whatever raised it (`Environment.step`, the callbacks of the settling step),
`execute_until` raises `env.failure` before it returns, and no settle pass, so no decision round, runs after a failure;
but a failure raised without `fail` cannot stop cleanup code that runs before it reaches the environment, which is why
the rule above holds.

**Open, waits for Davide's ruling (Open 1 of the stage 1 review):** the default speed profile slows a vehicle in
proportion to its battery level (`speed.py`, `battery_degradation_fn`), so a nearly empty vehicle crawls rather than
fails; a drain beyond the level, or a run that starts at rest with a level of 0 or one that does not cover the next arc,
fails it (stage 1's fix of B1). Either that default stays and the guide says so, or it becomes no degradation from
0.19.0, which re-pins every time of a test that uses the default profile with a battery. Until he rules, this task
leaves the default profile as it is and pins no time or outcome of a vehicle travelling just above an empty battery.

Events:

```python
@event_type("mission.confirmed", touches={"agv": ("mission", "queue")})
class MissionConfirmed(DomainEvent):
    mission: str; agv: str; pallet: str; origin: str; destination: str; after: str | None
@event_type("mission.started", touches={"agv": ("mission", "queue")})
class MissionStarted(DomainEvent): mission: str; agv: str
@event_type("mission.state_changed", touches={"agv": ("mission", "queue")})
class MissionStateChanged(DomainEvent): mission: str; agv: str; state: str; previous: str; reason: str
@event_type("mission.revoked", touches={"agv": ("queue",)})
class MissionRevoked(DomainEvent): mission: str; agv: str
@event_type("mission.concluded", touches={"agv": ("mission",)})
class MissionConcluded(DomainEvent): mission: str; agv: str
@event_type("service.started")
class ServiceStarted(DomainEvent): holder: str; position: str; agv: str; mission: str; operation: str
@event_type("service.phase")
class ServicePhase(DomainEvent): holder: str; position: str; agv: str; mission: str; phase: str
                                 duration: float; distance: float
@event_type("service.ended")
class ServiceEnded(DomainEvent): holder: str; position: str; agv: str; mission: str; operation: str
    # the holder kinds that record their service add their touches (plan 2: rack.serving, Task 24; truck.inside,
    # Task 28)
@event_type("parking.reserved", touches={"parking_area": ("reserved",)})
class ParkingReserved(DomainEvent): area: str; agv: str
@event_type("parking.released", touches={"parking_area": ("reserved",)})
class ParkingReleased(DomainEvent): area: str; agv: str; reason: str
# parking.entered now touches ("reserved", "parked"); parking.left ("parked")
@event_type("charging.reserved", touches={"charging_station": ("reserved", "queue")})
class ChargingReserved(DomainEvent): station: str; agv: str; from_queue: bool
@event_type("charging.requested", touches={"charging_station": ("queue",)})
class ChargingRequested(DomainEvent): station: str; agv: str
@event_type("charging.left", touches={"charging_station": ("slots_in_use",)})
class ChargingLeft(DomainEvent): station: str; agv: str
# charging.started (arrival and start of the charge) touches ("reserved", "slots_in_use"); charging.ended none
```

`agv.routed` reports the purpose as its reason for `rest`, `make_way` and `charging`, `travel` for a mission's
travels, and the traffic reasons as today.

- [ ] Tests (`test_fleet_commands.py`), on the five-node line declared by hand with two buffers (`WH-A` source of
  `A`, capacity 2, at `WH_A_OUT`; `WH-B` sink, capacity 2, at `WH_B_IN`), free flow: one test per command and rule of
  the list above, each asserting the rule name and that nothing changed (reservations, queues, no event since the
  call); `test_a_failed_check_changes_nothing` over every rule with `FullReplay`; `assign` then `revoke` in one
  instant (Review Focus 1); two replacements, then a revoke; a queue of three with `after` and a revoke of the middle
  one relinks the third to the first; `send` to a full parking area, counting a reservation; `charge` to a level
  already reached; a destination of a test holder retired by the test is `holder_retired`; a fleet of two `AGVType`s
  raises; a `MissionRules` refusing each command once (the rule raised, nothing changed) and its `confirmed`,
  `revoked`, `replaced`, `charging` and `concluded` called once each in order, and its `departed` called once for
  each node a vehicle leaves, after `parking.left` when the node is a parking node.
- [ ] Tests (`test_missions.py`): one mission from `vehicle-0` at `N1`: `mission.started` at 0, `pallet.moved` onto
  the vehicle at 6.5 (4.5 of travel, 1.0 pick, 1.0 load), concluded at 20.976315789473684 (the 0.18.0 delivery time of
  the builder's first order); vehicle states and their durations sum to 20.976315789473684; the source refills
  position 0 at 6.5; the sink removes the pallet at the conclusion; `PalletInvariants` and `FullReplay` hold. A
  scripted give-up (a `ReservationController` with a policy that answers `GiveUp(2.5)`): the mission is `CONFIRMED`
  with `give_ups == 1`, the vehicle in `TRAFFIC_WAIT` from the give-up to the restart at the give-up time plus 2.5,
  and a revocation during the delay makes it `IDLE` at once; the vehicle enters the delay by `transition_to`, with no
  open wait. `test_the_give_up_bound_ends_in_a_deadlock_failure` (end to end, `StandardTrafficPolicy`, a head-on
  pair on a world where neither member has a node to be moved to, so that the test holds whatever the ruling on Open
  2): the mission gives up `max_give_ups` times, restarting after each delay, and the run fails with
  `RunFailure(deadlock)` at the meeting after the bound. A queue of two runs back to back; a vehicle type without a
  battery runs a mission (also under `FastestRouter` and a kinematic profile): its state has `battery: None`, its
  `agv.move_ended` events carry `battery: None`, its times are those of a full battery, and no `agv.battery_changed`
  is emitted; the reason of `agv.routed` is `rest`, `make_way` or `charging` for the three purposes of `send` and
  `charge`; `may_give_up` is false with a pallet on board; a drain that fails the run during a mission names the
  mission in `detail["mission"]`; a `Fleet` and a `FleetCoordinator` built in one process share the kind `fleet`, and
  under `ReservationController` the `Fleet`'s state has `pending == []` and counts its vehicle's
  `traffic.wait_started` in `waits` (`FullReplay`).
- [ ] Tests (`test_services.py`), with `PhasedBuffer(Buffer)` defined in the test (it overrides `service` and
  `service_lock`), a source buffer and the vehicle on one node `S`, free flow, load 1.0 and unload 2.0:
  `test_phases_around_the_base_time` (before `lift` 6.0, after `descent` 3.0: pallet on board at 1.0, `DROPPING_OFF`
  and `service.started` at 1.0, phases `lift` at 1.0, `base` at 7.0, `descent` at 9.0, the position occupied at 9.0,
  `service.ended` and `mission.concluded` at 12.0, vehicle `SERVICE` from 0.0 to 12.0, the travels having no arc);
  `test_leaving_is_a_timed_phase` (before `travel_in` 6.0 over 6.0 m loaded, leave `travel_out` 3.0 over 6.0 m,
  battery 100 with the default depletion: level 94.0 at 7.0, pallet placed at 9.0, `LEAVING` from 9.0, level 88.0 and
  concluded at 12.0, state durations summing to 12.0); `test_a_lock_serialises_services` (two vehicles, one lock: the
  second is `OPERATIONAL_WAIT` from 1.0 to 12.0 with its mission in `loaded_travel`, then served from 12.0 to 23.0);
  `test_a_drain_in_a_phase_fails_the_run` (`battery_depleted` at the phase's end with `detail["cause"] ==
  "service"`; and, by the rule of stage 1's fix of B1, a phase that drains the battery to exactly 0, which is legal,
  is followed by a travel that cannot start: the run fails at that travel's start with `battery_depleted`, cause
  `arc`, the level 0.0 unchanged, and does not stall); `test_a_base_only_service_emits_no_service_event` (plan 1's
  buffer missions keep every expected time
  and event sequence); a `leave` on a pick-up raises; `LiftSpeeds` with 0 or NaN raises; `FullReplay` and
  `PalletInvariants` in every test.
- [ ] Tests (`test_places.py`): `test_a_place_is_reserved_occupied_and_released` (parking: reserved at the `send`,
  parked at the arrival, freed at the instant of the vehicle's `agv.move_started` from the node); `arrive` before
  activation, and after activation for a vehicle elsewhere raises; `test_a_rest_move_is_pre_empted` (an `assign`
  during a rest move to the area: the vehicle stops at `stop_node` as predicted, `parking.released` with `preempted`
  at the decision, the unloaded leg starts at the stop instant from that node); a `charge` during a make-way move is
  pre-empted the same way; a give-up of a rest move releases with `stopped`; `send` to a moving vehicle is refused;
  `test_a_place_is_held_until_the_vehicle_leaves` (charging: reserved at the decision, `charging.started` at the
  arrival, `charging.ended` at the level, `charging.left` at the departure, a new `assign` refused in between);
  `test_the_queue_is_first_in_first_out` (one place, three vehicles: grants in request order at each departure);
  `test_idle_power_drains_while_queued_to_charge` (a vehicle with idle power queued in `CHARGING_WAIT` away from the
  station loses `idle_power` per unit time, read by `battery_level_now` and accounted at its next event, and nothing
  while in `CHARGING`);
  Review Focus 6 (a charged vehicle with a queued mission starts it, and its departure reserves the place for the
  queue's head at the same instant, whose rest move is interrupted at the predicted stop node); `charge` to a queued
  vehicle is refused `vehicle_charging`; `test_ac22_full_station_and_parking` (companion AC-22: a station and a
  parking area of one place each, both occupied; a second vehicle's charge records a request and it is in
  `CHARGING_WAIT` with no place beyond capacity; a third vehicle's move to the parking area is `parking_full`; the
  charged vehicle keeps its place until it leaves, and then the request gets it); `FullReplay` in every test.
- [ ] Regenerate the trace and map fixtures whose recorded parking or charging state changed; list each.
- [ ] Implement.
- [ ] Focused run, full suite, the overhead gate.
- [ ] Commit `feat(intralogistics): missions, fleet commands, services in phases, places and the mission executor`.

**Acceptance:** `travel.py` is used only through `TravelExecutor` and `standard_target`; the `FleetCoordinator`
tests are unchanged apart from the regenerated fixtures.

### Task 10 — `Coordinator`, its round and hooks, the controller and the view (W6, W25, W27, W35, W40, W49)

**Create:** `src/simulatte/intralogistics/control.py`, `src/simulatte/intralogistics/view.py`,
`src/simulatte/intralogistics/coordinator.py`, `tests/intralogistics/test_decision_round.py`,
`tests/intralogistics/test_view.py`.
**Modify:** `src/simulatte/intralogistics/reservation.py` (make-way through `Fleet.make_way` and the coordinator),
`events.py`, `__init__.py`, `src/simulatte/layout/types.py` (`coordinator` is not placed).

**Interfaces (produces):**

```python
# control.py
class Trigger(StrEnum):
    REQUEST_OPENED = "request_opened"; PALLET_CREATED = "pallet_created"; POSITION_FREED = "position_freed"
    POSITION_FILLED = "position_filled"; VEHICLE_IDLE = "vehicle_idle"; VEHICLE_READY = "vehicle_ready"
    MISSION_RETURNED = "mission_returned"; PLACE_FREED = "place_freed"; TRUCK_ARRIVED = "truck_arrived"
    TIMER = "timer"
# POSITION_FILLED: a position becomes occupied (Position._place), subject the position. PLACE_FREED: a parking or
# station place is freed or released (Task 9), subject the area or station. TRUCK_ARRIVED: raised by plan 2's Truck
# (Task 28), subject the truck. A layer above defines its own StrEnum (plan 3's PlantTrigger): raise_trigger and
# `listens` accept a member of any StrEnum.

@dataclass(frozen=True)
class Assign: pallet: Pallet; destination: Position; agv: AGV; after: Mission | None = None
             request: TransportRequest | None = None
@dataclass(frozen=True)
class Revoke: mission: Mission
@dataclass(frozen=True)
class ReplacePallet: mission: Mission; pallet: Pallet
@dataclass(frozen=True)
class Send: agv: AGV; target: Node | ParkingArea | ChargingStation; purpose: SendPurpose = "rest"
@dataclass(frozen=True)
class Charge: agv: AGV; station: ChargingStation; until: float = 1.0
@dataclass(frozen=True)
class Stay: agv: AGV
@dataclass(frozen=True)
class Wait: until: float
Decision = Assign | Revoke | ReplacePallet | Send | Charge | Stay

class InvalidDecision(Exception):
    def __init__(self, rule: str, message: str, *, slot: str | None = None) -> None: ...
    rule: str; slot: str | None          # slot: set by a helper slot asked through the view; the round prefers it
RULES: frozenset[str]   # every rule name of Task 9's list plus "stay_on_service_node", "wait_not_later",
                        # "request_closed", "request_mismatch", "not_idle", and every name registered below
def register_rules(names: Iterable[str]) -> None: ...   # adds names to RULES; a name registered twice is a no-op;
                                                        # used by plan 2's components and plan 3's rules

class Dispatch(Protocol):
    listens: frozenset[StrEnum]
    def decide(self, view: View) -> Assign | Wait | None: ...
class Rest(Protocol):
    listens: frozenset[StrEnum]
    def decide(self, view: View) -> Send | Stay | Wait | None: ...
class Charging(Protocol):
    listens: frozenset[StrEnum]
    def decide(self, view: View) -> Charge | Wait | None: ...

class Controller:
    def __init__(self, *, charging: Charging | None = None, dispatch: Dispatch | None = None,
                 rest: Rest | None = None) -> None: ...
    charging: Charging | None; dispatch: Dispatch | None; rest: Rest | None
    asking: str                     # "charging" | "dispatch" | "rest"; a joint controller sets its own name
    @property
    def decides_rest(self) -> bool: ...        # rest is not None; a joint controller may override
    def listens(self) -> frozenset[StrEnum]: ...
    def decide(self, view: View) -> Iterable[Decision | Wait]: ...
        # the default: for charging, dispatch, rest in this order, a slot that listens to a raised trigger (or whose
        # name is the subject of a raised TIMER) is asked until it returns None or a Wait; each answer is yielded
        # before the next question, so that it is applied first

# coordinator.py
@dataclass(eq=False)
class TransportRequest:
    id: str; pallet: Pallet; destination: Position | Holder; opened_at: float
    mission: Mission | None = None
    @property
    def open(self) -> bool: ...

class Coordinator(Entity, kind="coordinator"):
    def __init__(self, *, env: Environment, fleets: Sequence[Fleet], controller: Controller | None = None,
                 max_round_decisions: int = 10_000, name: str | None = None, label: str | None = None) -> None: ...
    fleets: tuple[Fleet, ...]; controller: Controller
    @property
    def requests(self) -> tuple[TransportRequest, ...]: ...       # open, in opening order
    @property
    def view(self) -> View: ...
    def request(self, pallet: Pallet, destination: Position | Holder) -> TransportRequest: ...
    def cancel(self, request: TransportRequest) -> None: ...
    def raise_trigger(self, trigger: StrEnum, subject: object | None = None) -> None: ...
    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool: ...
    # hooks of a layer above (W49); plan 3's PlantCoordinator overrides all three (Tasks 40, 41, 48)
    def before_round(self) -> None: ...        # default nothing; called once per settle pass that has a raised
                                               # trigger, before the first call of controller.decide
    def apply(self, item: Decision) -> tuple[str, ...]: ...   # validates and applies one item; returns the
                                                             # subjects of its decision.applied
    def inputs(self, item: object) -> dict[str, Any]: ...    # the diagnosis inputs named below; subclasses add keys
    def add(self, fleet: Fleet) -> None: ...          # before activation (RuntimeError after); a fleet joins once
    @staticmethod
    def of(env: Environment) -> Coordinator | None: ...   # the environment's coordinator, if one was built

# view.py
class View:
    @property
    def now(self) -> float: ...
    def raised(self) -> tuple[tuple[StrEnum, object | None], ...]: ...   # this round, in raising order
    def fleets(self) -> tuple[Fleet, ...]: ...
    def requests(self) -> tuple[TransportRequest, ...]: ...
    def idle_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]: ...   # not busy, no queue, not ready
    def ready_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]: ...  # a queued mission about to start
    def moving_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]: ... # on a rest or make-way move
    def queue(self, agv: AGV) -> tuple[Mission, ...]: ...
    def node(self, agv: AGV) -> Node: ...
    def level(self, agv: AGV) -> float | None: ...          # battery_level_now; None without a battery
    def capacity(self, agv: AGV) -> float | None: ...
    def free_positions(self, holder: Holder) -> tuple[Position, ...]: ...
    def first_free(self, destination: Position | Holder, agv: AGV | None = None) -> Position | None: ...
    def pallets(self, sku: SKU | None = None, *, holder: Holder | None = None,
                available: bool = False) -> tuple[Pallet, ...]: ...
    def route_cost(self, agv: AGV, origin: Node | Position, destination: Node | Position, *,
                   load_weight: float = 0.0, purpose: str = "travel", loaded: bool = False) -> float: ...
        # inf without a route; costs compare within one router
    def energy(self, agv: AGV, origin: Node | Position, destination: Node | Position, *,
               load_weight: float = 0.0, loaded: bool = False) -> float: ...
        # the router's route, arc by arc with estimate_arc_energy at the arc cap, summed with math.fsum; inf
        # without a route
    def stations(self, fleet: Fleet) -> tuple[ChargingStation, ...]: ...
    def station_use(self, station: ChargingStation) -> StationUse: ...   # Task 9's StationUse
    def parking(self, fleet: Fleet) -> tuple[ParkingArea, ...]: ...
    def parking_free(self, area: ParkingArea) -> int: ...   # available places, counting reservations
    def on_service_node(self, agv: AGV) -> bool: ...        # under a controller that controls occupancy only
    def standard_target(self, agv: AGV) -> Node | None: ... # standard_target(idle=True, purpose="rest")
```

The view is the coordinator's, read-only by convention: it exposes no command and no random stream, and it returns
tuples and numbers, not the internal lists. A `Position` given to `route_cost` or `energy` stands for its node; for a
holder with an approach (composed by plan 2, Task 26) an origin position is left after a drop-off when `loaded` is
false and after a pick-up when true, and a destination position is reached to pick up when `loaded` is false and to
drop off when true. `first_free(destination, agv)` returns the first `FREE` position in index order, and with `agv`
given the first whose holder's `check_reachable(position, agv, "drop_off")` is None.

The round, fixed: it is the coordinator's `at_settle` callback and runs only when a trigger was raised at the current
instant. `raise_trigger` records `(trigger, subject)` (a pair once per round: the set is cleared when the round takes
it) and schedules one wake-up event at `now`, unless a wake-up is already pending at `now` or the round itself is
running (stage 1 review, point 5). The reason: a settle pass follows a processed event only (`at_settle` then `run()` on
an empty queue gives no pass; with one event at 5 the only pass is at 5), and the environment gives no way to tell
whether a call comes from inside a step (`active_process` is None in a timer callback of the reservation controller and
inside a pass). Raised inside a step, the wake-up is processed at the same instant before the pass that would follow
anyway; raised from user code before `run` or between runs, or from another settle callback after the round, it makes a
pass follow. Every pass a wake-up adds counts towards `settle_limit` (Task 2), so a loop of wake-ups fails the run as
`stalled`. `run(until=t)` and `run(until=event)` return without a pass at the stop instant: right after them the state
shows the instant's physical updates and not its decisions, and a test that reads the decisions of an instant runs past
it (a later `until`, or `env.step()` until `env.peek()` is later). No pass, so no round, runs after a failure (Task 9,
failures). A round calls `before_round()` once, then `controller.decide(view)`, applies each yielded item in turn
through `apply(item)` and emits `decision.applied`; triggers raised by what it applies join the raised set; when a call
applied anything, `decide` is called again; the round ends after a call that applied nothing. Then, in vehicle id order:
each ready vehicle without a charge starts its next mission; when `controller.decides_rest`, a vehicle raised
`VEHICLE_IDLE` this instant that is still idle on a service node, for which `view.standard_target` finds a node, fails
the run with `invalid_decision`, slot `rest`, rule `stay_on_service_node`; each vehicle raised `VEHICLE_IDLE` or
`MISSION_RETURNED` that is still idle is passed to `traffic_controller.idle(agv)` (the 0.18.0 order: dispatch first,
then make-way). An `InvalidDecision` from a command becomes `fail(..., "invalid_decision", ...)` with `slot` the
exception's `slot` when set, else `controller.asking`, `decision = repr(item)`, `rule`, and `inputs(item)`: the raised
triggers, the vehicle's node, state, level and queue, the pallet's position and the destination's state. `Wait(until)`
with `until <= now` is `invalid_decision` with rule `wait_not_later`; a later one schedules one `TIMER` trigger with the
asking slot's name as subject. More than `max_round_decisions` decisions in one round fail the run as `stalled`, whether
or not they changed the state (a hard cap, as the settle limit of Task 2, W35). At activation no vehicle trigger is
raised; requests and pallets created before activation are raised at time 0.

`Assign` with a `request` validates that the request is open (`request_closed`) and names the same pallet and a
destination equal to or holding the assigned position (`request_mismatch`), then closes it with the mission. `Stay`
validates that the vehicle is idle (`not_idle`) and the stay rule above. `make_way` keeps the 0.18.0 rules of
`FleetCoordinator.make_way` (refusals, the chain of nodes made way from, the instant guard, the standard search with
its fallback, a given target checked for a route and an available parking place) and moves through `fleet.send(agv,
target, "make_way")`. `ReservationController` keeps calling `agv.fleet.make_way(...)` for an idle blocker when the
policy did not answer `StayIdle`: for a `FleetCoordinator` as today, for a `Fleet` through `Fleet.make_way`, which is
`coordinator.make_way(...)` and a refusal (False) without a coordinator (Task 9). One coordinator per environment
(`ValueError` for a second); a fleet joins one coordinator.

**Open, waits for Davide's ruling (Open 2 of the stage 1 review; see Task 9):** whether a vehicle in the retry delay
of a give-up may be moved out of the way. As written, `make_way` keeps the 0.18.0 refusal of a vehicle that is not
`IDLE`, and `send` refuses a vehicle with a queued mission, so such a vehicle is never made way. The note concerns the
retry delay only: a vehicle in `CHARGING_WAIT` whose charge request is queued and that is not travelling is an
exception to the `IDLE` refusal, and is made way (Task 9's rule for `send` with purpose `make_way`; Task 11,
`test_a_queued_vehicle_makes_way`). Until he rules, this task restates the 0.18.0 refusals for the other states and
writes neither the branch for a vehicle in its retry delay nor a test of it, and the implementer asks (execution file,
"When the maintainer is needed").

Recorded state of `coordinator`: `requests` (list of open request ids). Events:

```python
@event_type("request.opened", touches={"coordinator": ("requests",)})
class RequestOpened(DomainEvent): request: str; pallet: str; destination: str
@event_type("request.closed", touches={"coordinator": ("requests",)})
class RequestClosed(DomainEvent): request: str; mission: str | None; reason: str   # "assigned" | "cancelled"
@event_type("decision.applied")
class DecisionApplied(DomainEvent): coordinator: str; slot: str; decision: str; subjects: tuple[str, ...]
```

- [ ] Tests (`test_decision_round.py`), with scripted slots that return a list of answers: a round only at an instant
  with a raised trigger (three timeouts and no trigger: no `decide` call); a slot asked only for the triggers it listens
  to; the fixed order charging, dispatch, rest; each decision applied before the next question (the second answer sees
  the first's reservation through the view); `decide` called again after a call that applied something and the round
  ends after an empty call; `Wait(until=7)` asks that slot again at 7 and not before, `Wait(until=now)` fails with
  `wait_not_later`; the double booking of Review Focus 2 fails with slot `dispatch`, rule `pallet_taken` and the inputs
  named above; a request served by `Assign(request=...)` is closed with `request.closed` and a mismatching one fails;
  ready vehicles start at the end of the round and a `Charge` in the same round keeps the mission confirmed; the stay
  rule with a rest slot that answers `Stay` on a buffer node under `ReservationController`, and no failure under free
  flow or when the search finds no node; a joint controller subclass yielding a list; a second coordinator raises;
  `max_round_decisions=5` with an endless slot fails as `stalled`; `FullReplay` and `PalletInvariants` hold; a run with
  the round and no subscriber has the digest of the same run with every subscriber attached. Hooks: a subclass
  overriding `before_round` (called once per pass with a raised trigger, before the first `decide`, not at all without
  one), `apply` (its subjects in `decision.applied`) and `inputs` (its keys in the diagnosis); a trigger of a `StrEnum`
  defined in the test raised and listened to; `InvalidDecision(..., slot="helper")` from a command fails the run with
  slot `helper`; `register_rules` adds names and a second registration of one is a no-op. Wake-ups and passes: a request
  opened before `run` on an otherwise empty queue gets its round at 0; a trigger raised inside a step adds no settle
  pass to the instant (passes counted with and without the trigger); a trigger raised by a settle callback registered
  after the coordinator's gets a second pass at the same instant; a settle callback that raises a trigger at every pass
  fails the run as `stalled` at `settle_limit`; after `run(until=event)` stops at an instant at which a trigger was
  raised, no decision of that instant is applied yet, and running past it applies them; a round whose second answer
  is an `InvalidDecision` emits no `decision.applied` and runs no further pass after `run.failed`.
- [ ] Tests (`test_view.py`): each query on a hand-built world with known values (idle and ready vehicles in id
  order, a vehicle on a rest move in `moving_vehicles` and not in `idle_vehicles`, `first_free` with and without a
  vehicle, `route_cost` equal to the router's cost and `inf` without a route, the same for a buffer position as for
  its node, `energy` equal to the `math.fsum` of `estimate_arc_energy` over the route's arcs, `station_use` as a
  `StationUse` with a queued request, `parking_free` counting a reservation, `on_service_node` false under free
  flow); the view exposes no attribute that is a command or a random stream (`dir()` check against an allow-list).
- [ ] Tests, make-way: these tests of `test_idle_traffic.py` are restated here against `coordinator.make_way`, with
  the same expected nodes, times and refusals: `test_make_way_refuses_what_cannot_move`,
  `test_make_way_takes_the_given_target`, `test_make_way_falls_back_to_a_root_with_room`,
  `test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission`,
  `test_make_way_refuses_a_target_the_router_cannot_reach`,
  `test_a_make_way_move_that_ends_at_once_is_not_repeated_at_the_same_instant`; `StayIdle` skips the call. Part C,
  Task 13 migrates the whole file and drops these copies.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(intralogistics): the coordinator, its decision round and hooks, the controller and the view`.

### Task 11 — Stock slots (W8, W54, §5.4)

**Create:** `tests/intralogistics/test_stock_slots.py`.
**Modify:** `src/simulatte/intralogistics/policies.py` (add the classes below; the old strategies stay until Task 18;
the existing `StayInPlace` gains `decide` and `listens` beside `reposition`), `__init__.py`.

**Interfaces (produces):**

```python
class NearestIdle:      # Dispatch; listens REQUEST_OPENED, VEHICLE_IDLE, POSITION_FREED, PALLET_CREATED, TIMER
    def decide(self, view: View) -> Assign | None: ...
class RoundRobin:       # Dispatch; same triggers; a cursor over idle compatible vehicles, fleet then id order
    def __init__(self) -> None: ...
    def decide(self, view: View) -> Assign | None: ...
class StayInPlace:      # Rest; listens VEHICLE_IDLE
    def decide(self, view: View) -> Send | None: ...
class NearestParking:   # Rest; listens VEHICLE_IDLE
    def decide(self, view: View) -> Send | None: ...
class ThresholdThenFull:  # Charging; listens VEHICLE_IDLE, VEHICLE_READY
    def __init__(self, threshold: float = 0.2, until: float = 1.0) -> None: ...
    def decide(self, view: View) -> Charge | None: ...
class EnergyAware:        # Charging; listens VEHICLE_IDLE, VEHICLE_READY
    def __init__(self, reserve: float = 0.0, until: float = 1.0) -> None: ...
    def decide(self, view: View) -> Charge | None: ...
```

Behaviour, fixed: `NearestIdle` takes the open requests in opening order and answers for the first one it can serve:
its pallet has no exit reservation, `view.first_free(destination)` is a position, and some idle vehicle of a fleet
whose type is compatible with the pallet and the position has a finite cost `route_cost(agv, view.node(agv), <the
pallet's position>, loaded=False)`; the vehicle of least `(cost, id)` gets `Assign(pallet, position, agv,
request=request)`. `RoundRobin` picks the vehicle by its cursor instead and advances it per answer. `StayInPlace`
answers, for the first vehicle in id order that was raised idle this round, is still idle, `view.on_service_node(agv)`
and has a `standard_target`, `Send(agv, target, "rest")`; otherwise None (staying elsewhere is the absence of a
decision). `NearestParking` sends each such raised vehicle that is not on a parking node to the area with an available
place of least `route_cost` (ties by the fleet's area order) and falls back to `StayInPlace` when none has a place.
The two charging slots answer only for a vehicle of `view.idle_vehicles()` or `view.ready_vehicles()` with a battery
whose level is below `until × capacity` (W54), so that they never return a charge the fleet refuses (`level_reached`,
`vehicle_charging`). `ThresholdThenFull` answers for such a raised vehicle whose `level / capacity <= threshold`:
`Charge(agv, station, until)` at the station of least route cost among those whose `view.energy` the level covers,
else the station of least route cost, ties by the fleet's station order; None when no station has a route; a full
station queues the vehicle (Task 9). `EnergyAware` charges such a ready vehicle whose level is below the energy from
its node to its next mission's origin (unloaded), from the origin to the destination (with the pallet's weight,
`loaded=True`, positions given as positions) and from the destination to the nearest station, plus `reserve *
capacity`, summed with `math.fsum`; and such an idle vehicle whose level is at most the energy from its node to the
nearest station plus `reserve * capacity`. Thresholds and reserves outside `[0, 1]`, and `until` outside `(0, 1]`,
raise `ValueError`.

`EnergyAware`'s reserve and the move after a charging decision (stage 1 review, point 10). The idle rule compares with
"at most", not "below": with the default `reserve=0.0`, a vehicle whose level is below the energy to the nearest
station can no longer reach it, so "below" would charge only vehicles that cannot get there. Neither rule covers a
move that follows: the rest slot is asked after the charging slot in the same round and moves a vehicle the charging
slot left uncharged, and a make-way move may come at any time, so after a mission that leaves just the way to the
station a move away from it can empty the battery. The reserve is what covers those moves. The docstring states that
`reserve * capacity` must cover the most energy a rest or make-way move of the model adds to the way to a station (the
move, plus the way from its target to the nearest station, less the way from where it started), that the default 0.0
covers a model without such moves only, and that the charging slot is asked again at the `VEHICLE_IDLE` that ends a
move. A `Charge` answered in a round makes the vehicle busy, so the rest slot asked after it in the same round does
not move it.

**Open, waits for Davide's ruling (Open 1 of the stage 1 review; see Task 9):** the default speed profile slows a
vehicle with its battery level, so the energies the charging slots read (`view.energy`, at the arc cap) and the times
of the gate test below depend on that default. Until he rules, this task's tests compute their expected values with
the default profile as it is and pin no time or outcome of a vehicle travelling just above an empty battery, and the
implementer asks (execution file, "When the maintainer is needed").

- [ ] Tests: each class on a hand-built world with values computed in the test; `NearestIdle` ties by id, skips a
  request whose pallet was taken and one whose destination is full (Review Focus 5: served at the `POSITION_FREED`
  round); `RoundRobin` cycles; `StayInPlace` under `ReservationController` moves a vehicle off `WH_B_IN` to the
  standard search's node with reason `rest`, and does nothing under free flow; `NearestParking` takes a slot and
  falls back; `ThresholdThenFull` at exactly the threshold charges and just above does not, and prefers a reachable
  station; `EnergyAware` charges before a mission it cannot cover and not before one it can;
  `test_energy_aware_charges_an_idle_vehicle_with_just_the_way_left` (`reserve=0.0`, a level equal to the energy to
  the nearest station: `Charge`; a level above it: none);
  `test_energy_aware_reserve_covers_the_rest_move_after_a_mission` (a mission that leaves the way to the nearest
  station plus less than the extra energy of the rest move that `StayInPlace` or `NearestParking` would make: with
  `reserve=0.0` the rest slot sends the vehicle, asserted up to the `Send` and the start of the move only, a case that
  documents the limitation of the default reserve stated in the docstring, not a behaviour wanted; with a
  reserve that covers that move, the `Charge` is answered in the round that ends the mission, the rest slot does not
  move the vehicle, and it reaches the station); the give-up case of
  Review Focus 4; `WaitOnly` with `StayInPlace` leaves an idle blocker in place and the wait is reported stuck.
- [ ] Tests, charging places: `ThresholdThenFull` to a full station queues the vehicle;
  `test_a_queued_vehicle_is_moved_off_a_service_node` (`StayInPlace` under `ReservationController`);
  `test_a_queued_vehicle_makes_way` (`StandardTrafficPolicy`); Review Focus 7,
  `test_stock_charging_slots_answer_only_legal_charges` (a full battery under `ThresholdThenFull(threshold=1.0)`, a
  queued vehicle raised idle, and `EnergyAware` before a mission that needs more than `until`: no answer, no
  failure).
- [ ] Test `test_three_transfers_keep_the_018_times` (the gate): the builder's line and components built by hand on
  the new layer (two vehicles at `N1`, `WH-A` source of `A` and `B` with capacity 100, `WH-B` sink with capacity 2,
  pick, put, load and unload 1.0, `TrapezoidalProfile(2.0, 1.0, 1.0)`, battery 100, `Controller(charging=
  ThresholdThenFull(), dispatch=NearestIdle(), rest=StayInPlace())`), three requests of `A` at time 0: missions
  conclude at 20.976315789473684, 20.976315789473684 and 59.7914673046252 (the 0.18.0 delivery times), on `vehicle-0`,
  `vehicle-1` and `vehicle-0`; final levels 35.0 and 75.0. Written against the rule of stage 1's fix of B1: no level
  of this test reaches 0, so neither a depletion nor a stall bears on it.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(intralogistics): stock dispatch, rest and charging slots`.

**Acceptance (gate):** part B complete; `FleetCoordinator` and its tests unchanged since part A, apart from what Task
9 lists (the regenerated fixtures, any stuck-wait count moved by the disposition of `CHARGING_WAIT`, and any level moved
by idle power that drains in `CHARGING_WAIT`).

## Self-review

- Spec coverage: W4, W14, §5.1 (Task 8); §5.2 `Buffer` with source, sink and named service streams, holders and
  W46's services in phases (Tasks 8, 9); §5.2 parking and charging places with W48's queue, W47's pre-emption (Task
  9); §5.3 missions, states, the confirmation transaction, `Fleet` commands, `MissionExecutor`, the explicit executor
  interface, W49's `MissionRules` (Task 9); W25 and the coordinator, requests and the make-way callback, W40's
  request events, W49's hooks (Task 10); W6, W27 and W35 round, triggers, `Wait(until)`, view, controller (Task 10);
  §5.4 stock slots and the service-node rule, W54's guards (Tasks 10, 11); W28 give-up return and restart, the retry
  delay in `traffic_wait` (Task 9); W29 one type per fleet (Task 9); §5.7 battery switched off, W41 (Task 9); W42
  (Task 9). Collectors, builder, migration and removal are part C.
- Types: `Trigger`, `Assign`/`Revoke`/`ReplacePallet`/`Send`/`Charge`/`Stay`/`Wait`, `InvalidDecision` (with
  `slot`), `register_rules`, `Fleet` commands, `moving`, `start_node`, `MissionRules`, `MissionState`, `Phase`,
  `Service`, `LiftSpeeds`, `TransportRequest`, `Coordinator.before_round`/`apply`/`inputs`, `View` queries,
  `StationUse`, `ParkingArea` and `ChargingStation` places, `TravelExecutor.stop_node` and `SendPurpose` are used with
  these names in part C and plans 2 to 5.
- Extension points and the tasks that fill them: `Holder.service`, `service_lock`, `approach`, `lanes`,
  `check_reachable` (plan 2, Tasks 24 to 26 and 28); the touches of the pallet, position and service events (plan 2,
  Tasks 23 to 25 and 28); `Trigger.TRUCK_ARRIVED` (plan 2, Task 28); `register_rules` (plan 2, Tasks 24, 25, 28;
  plan 3, Task 41); `MissionRules` and the coordinator's hooks (plan 3, Tasks 40 to 44 and 48).
- Proportion: interfaces, fixed rules and test assertions; no bodies.
