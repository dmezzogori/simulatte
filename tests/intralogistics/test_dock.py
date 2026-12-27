"""The dock and the truck: a place for one truck, and a holder loaded from the dock's node by a drop-off service whose
phases are the travel in along half the bed and the travel out."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from typing import Any

import pytest

from simulatte.entities import EntityCreated, EntityRetired
from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import control
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Controller, InvalidDecision, Trigger
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.dock import Dock, Truck
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveStarted,
    MissionStateChanged,
    PalletMoved,
    PalletRemoved,
    ServiceEnded,
    ServiceStarted,
    TruckArrived,
    TruckDeparted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.kinematics import Kinematics
from simulatte.intralogistics.metrics import FleetKPIs
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import (
    Phase,
    PositionState,
    Service,
    create_pallet,
    live_pallets,
    remove_pallet,
)
from simulatte.intralogistics.policies import NearestIdle
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.layout import Explicit, LayoutBundle, LayoutNotReady
from tests.intralogistics.pallet_support import SKU_A, FakeMission, PalletInvariants, builder_type
from tests.intralogistics.traffic_support import FullReplay, Observed


class BedLimits:
    """A profile with ``limits``: a ``v_max`` of 1.0 loaded and 2.0 unloaded whatever the level; `seen` records each
    ``(load_weight, battery_level)`` it was asked about."""

    def __init__(self, loaded: float = 1.0, unloaded: float = 2.0) -> None:
        self.loaded, self.unloaded = loaded, unloaded
        self.seen: list[tuple[float, float]] = []

    def limits(self, load_weight: float, battery_level: float) -> Kinematics:
        self.seen.append((load_weight, battery_level))
        return Kinematics(self.loaded if load_weight > 0 else self.unloaded, 1.0, 1.0)

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / (self.loaded if load_weight > 0 else self.unloaded)


class BedTimes:
    """A profile without ``limits`` (not a kinematic profile): the same speeds through ``travel_time``; `seen` records
    each ``(distance, load_weight, battery_level)`` it was asked about; `answer` replaces the time when given."""

    def __init__(self, answer: float | None = None) -> None:
        self.answer = answer
        self.seen: list[tuple[float, float, float]] = []

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        self.seen.append((distance, load_weight, battery_level))
        if self.answer is not None:
            return self.answer
        return distance / (1.0 if load_weight > 0 else 2.0)


class Watching(Controller):
    """A joint controller that decides nothing and records the triggers raised for each round."""

    def __init__(self) -> None:
        super().__init__()
        self.rounds: list[tuple[float, tuple[tuple[Any, Any], ...]]] = []

    def decide(self, view: Any) -> Iterable[Any]:
        self.rounds.append((float(view.now), view.raised()))
        return ()


class DockWorld(Observed):
    """The dock ``dock-D`` at node ``D`` (12 m long, 2 m wide) with a source buffer ``SRC`` of ``A`` at ``D`` and
    `vehicles` vehicles there (load time 1.0, unload time 2.0, a battery of 100 and `profile`: 1.0 m/s loaded, 2.0 m/s
    unloaded), a sink ``SNK`` at ``N`` 5 m to the west when `sink`, under free flow."""

    def __init__(
        self,
        *,
        vehicles: int = 1,
        profile: Any = None,
        battery: float | None = 100.0,
        dock_at: str = "D",
        sink: bool = True,
        controller: Controller | None = None,
        length: float = 12.0,
        observed: bool = True,
        **type_options: Any,
    ) -> None:
        env = self.env = Environment(debug=observed)
        if observed:
            self.replay = FullReplay(env)
            self.invariants = PalletInvariants(env)
        d, n = Node("D", 0.0, 0.0), Node("N", -5.0, 0.0)
        env.layout.set_network(Explicit(LayoutGraph([d, n], [Arc(d, n, bidirectional=True)])))
        ref = env.layout.node
        self.profile = BedLimits() if profile is None else profile
        kind = builder_type(
            name="bed",
            speed_profile=self.profile,
            battery_capacity=battery,
            load_time=1.0,
            unload_time=2.0,
            **type_options,
        )
        self.agvs = [AGV(env=env, agv_type=kind, agv_id=f"v{i}", initial_node=ref("D")) for i in range(vehicles)]
        self.source = Buffer(env=env, name="SRC", node=ref("D"), capacity=vehicles, source=[SKU_A])
        self.sink = Buffer(env=env, name="SNK", node=ref("N"), capacity=4, sink=False) if sink else None
        self.dock = Dock(env=env, name="dock-D", node=ref(dock_at), length=length, width=2.0)
        self.coordinator = None
        self.fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=self.agvs)
        if controller is not None:
            self.coordinator = Coordinator(env=env, fleets=[self.fleet], controller=controller)
        env.activate()

    def truck(self, capacity: int = 2, **options: Any) -> Truck:
        return Truck(env=self.env, dock=self.dock, capacity=capacity, **options)

    def drop(self, index: int, position: Any) -> Mission:
        """`index`'s vehicle takes the pallet of the source's position `index` to `position`."""
        pallet = self.source.positions[index].pallet
        assert pallet is not None
        return self.fleet.assign(pallet, position, self.agvs[index])


# --- the service -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("profile", [BedLimits, BedTimes], ids=["limits", "travel_time"])
def test_a_drop_off_into_a_truck(profile: type) -> None:
    w = DockWorld(profile=profile())
    kpis = FleetKPIs(w.fleet).attach(w.env)
    truck = w.truck(capacity=2)
    assert truck.id == "truck-0" and truck.positions[0].id == "truck-0/0" and truck.positions[1].node == w.dock.node
    mission = w.drop(0, truck.positions[0])
    inside = w.sample((0.5, 1.5, 11.5, 12.5), lambda: (truck.inside, w.env.entities.snapshot()["truck-0"]["inside"]))
    w.env.run()
    v0 = w.agvs[0]
    assert w.phases("v0") == [(1.0, "travel_in", 6.0), (7.0, "base", 2.0), (9.0, "travel_out", 3.0)]
    moves = [(float(e.t), e.target) for e in w.of(PalletMoved, pallet=mission.pallet.id)]
    assert moves == [(1.0, "v0"), (9.0, "truck-0/0")]  # in the truck at the end of the base time
    assert truck.positions[0].state is PositionState.OCCUPIED and mission.dropped_off_at == 9.0
    states = [(float(e.t), e.state) for e in w.of(MissionStateChanged, mission=mission.id)]
    assert (9.0, "leaving") in states and states[-1] == (12.0, "concluded")
    assert mission.concluded_at == 12.0
    (started,) = w.of(ServiceStarted)
    (ended,) = w.of(ServiceEnded)
    assert (float(started.t), float(ended.t)) == (1.0, 12.0)
    assert started.deltas.ops == (("set", "truck-0", "inside", "v0"),)
    assert ended.deltas.ops == (("set", "truck-0", "inside", None),)
    assert inside == [(0.5, (None, None)), (1.5, (v0, "v0")), (11.5, (v0, "v0")), (12.5, (None, None))]
    levels = [(float(e.t), e.battery) for e in w.of(AgvBatteryChanged, agv="v0")]
    assert levels == [(7.0, 94.0), (12.0, 88.0)]
    assert w.states("v0") == [(0.0, "IDLE", "SERVICE"), (12.0, "SERVICE", "IDLE")]
    assert kpis.scalars()["fleet-0/mission_distance"] == 12.0  # the bed, counted once
    assert w.invariants.checked > 0


def test_a_truck_serves_its_position_only_from_the_dock_node() -> None:
    w = DockWorld()
    truck = w.truck(capacity=3)
    assert [p.node for p in truck.positions] == [w.dock.node] * 3 and w.dock.node.id == "D"
    assert truck.service_nodes() == frozenset({w.dock.node})
    assert truck.service_lock(truck.positions[0]) is truck.service_lock(truck.positions[2])
    assert truck.capacity == 3 and truck.dock is w.dock and truck.free_positions() == truck.positions


def test_one_vehicle_inside_a_truck() -> None:
    w = DockWorld(vehicles=2)
    truck = w.truck(capacity=2)
    first, second = w.drop(0, truck.positions[0]), w.drop(1, truck.positions[1])
    w.env.run()
    assert w.states("v1") == [
        (0.0, "IDLE", "SERVICE"),
        (1.0, "SERVICE", "OPERATIONAL_WAIT"),
        (12.0, "OPERATIONAL_WAIT", "SERVICE"),
        (23.0, "SERVICE", "IDLE"),
    ]
    assert w.phases("v1") == [(12.0, "travel_in", 6.0), (18.0, "base", 2.0), (20.0, "travel_out", 3.0)]
    assert (first.concluded_at, second.concluded_at) == (12.0, 23.0)
    assert truck.pallets() == (first.pallet, second.pallet)


def test_a_truck_with_a_battery_share_and_without() -> None:
    """The level a profile is asked about is a share of the capacity: 0.5 at a level of 50 of 100, 1.0 without a
    battery."""
    w = DockWorld()
    truck = w.truck()
    battery = w.agvs[0].battery
    assert battery is not None
    battery.level = 50.0
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    service = truck.service(truck.positions[0], pallet, w.agvs[0], "drop_off")
    assert service == Service(
        before=Phase("travel_in", 6.0, 6.0, loaded=True), leave=Phase("travel_out", 3.0, 6.0, loaded=False)
    )
    assert w.profile.seen == [(1.0, 0.5), (0.0, 0.5)]
    w = DockWorld(battery=None)
    truck = w.truck()
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    truck.service(truck.positions[0], pallet, w.agvs[0], "drop_off")
    assert w.profile.seen == [(1.0, 1.0), (0.0, 1.0)]
    mission = w.drop(0, truck.positions[0])
    w.env.run()
    assert mission.concluded_at == 12.0 and w.agvs[0].battery is None


def test_a_profile_without_limits_is_asked_for_the_travel_time_of_half_the_bed() -> None:
    """A profile that is not a kinematic profile gives the phases through ``travel_time(length / 2, load_weight,
    level)``, loaded and unloaded, at the share of the battery."""
    w = DockWorld(profile=BedTimes())
    truck = w.truck()
    battery = w.agvs[0].battery
    assert battery is not None
    battery.level = 25.0
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    service = truck.service(truck.positions[0], pallet, w.agvs[0], "drop_off")
    assert (service.before, service.leave) == (
        Phase("travel_in", 6.0, 6.0, loaded=True),
        Phase("travel_out", 3.0, 6.0),
    )
    assert w.profile.seen == [(6.0, 1.0, 0.25), (6.0, 0.0, 0.25)]
    w.profile.seen.clear()
    battery.level = battery.capacity
    assert truck.service(truck.positions[0], pallet, w.agvs[0], "drop_off") == service
    assert w.profile.seen == [(6.0, 1.0, 1.0), (6.0, 0.0, 1.0)]


@pytest.mark.parametrize("speed", [0.0, -1.0, math.nan, math.inf])
def test_a_speed_that_is_not_positive_and_finite_raises_naming_the_type(speed: float) -> None:
    w = DockWorld(profile=BedLimits(loaded=speed))
    truck = w.truck()
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    with pytest.raises(ValueError, match="AGVType 'bed'"):
        truck.service(truck.positions[0], pallet, w.agvs[0], "drop_off")


@pytest.mark.parametrize("duration", [0.0, -1.0, math.nan, math.inf])
def test_a_travel_time_that_is_not_positive_and_finite_raises_naming_the_type(duration: float) -> None:
    w = DockWorld(profile=BedTimes(answer=duration))
    truck = w.truck()
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    with pytest.raises(ValueError, match="AGVType 'bed'"):
        truck.service(truck.positions[0], pallet, w.agvs[0], "drop_off")


def test_a_pick_up_from_a_truck_is_refused() -> None:
    w = DockWorld()
    truck = w.truck()
    mission = w.drop(0, truck.positions[0])
    w.env.run()
    assert mission.concluded_at == 12.0 and "no_pick_up" in control.RULES
    position, agv = truck.positions[0], w.agvs[0]
    assert truck.check_reachable(position, agv, "pick_up") == "no_pick_up"
    assert truck.check_reachable(position, agv, "drop_off") is None
    pallet = position.pallet
    assert pallet is not None and w.sink is not None
    before, events = w.env.entities.snapshot(), len(w.replay.events)
    with pytest.raises(InvalidDecision) as refused:
        w.fleet.assign(pallet, w.sink.positions[0], agv)
    assert refused.value.rule == "no_pick_up"
    assert w.env.entities.snapshot() == before and len(w.replay.events) == events
    assert position.exit_reserved_by is None
    with pytest.raises(ValueError, match="no_pick_up"):
        truck.service(position, pallet, agv, "pick_up")


# --- arrival and departure ---------------------------------------------------------------------------------------


def test_a_truck_arrives_at_the_dock() -> None:
    watching = Watching()
    w = DockWorld(controller=watching)
    assert w.dock.truck is None and w.env.entities.snapshot()["dock-D"]["truck"] is None
    truck = w.truck(capacity=2, label="Rossi")
    (created,) = [e for e in w.replay.events if isinstance(e, EntityCreated) and e.entity == truck.id]
    (arrived,) = w.of(TruckArrived)
    assert (arrived.truck, arrived.dock) == ("truck-0", "dock-D")
    assert arrived.deltas.ops == (("set", "dock-D", "truck", "truck-0"),)
    assert w.replay.events.index(created) + 1 == w.replay.events.index(arrived)
    assert w.dock.truck is truck and w.env.entities.snapshot()["dock-D"]["truck"] == "truck-0"
    state = w.env.entities.snapshot()["truck-0"]
    assert {key: state[key] for key in ("$kind", "capacity", "dock", "inside", "pallets", "label")} == {
        "$kind": "truck",
        "capacity": 2,
        "dock": "dock-D",
        "inside": None,
        "pallets": {},
        "label": "Rossi",
    }
    w.env.run(until=1.0)
    raised = [(trigger, subject) for _, rounds in watching.rounds for trigger, subject in rounds]
    assert [(trigger, subject) for trigger, subject in raised if trigger is Trigger.TRUCK_ARRIVED] == [
        (Trigger.TRUCK_ARRIVED, truck)
    ]


def test_a_truck_with_a_name_and_a_second_truck_at_an_occupied_dock() -> None:
    w = DockWorld()
    named = w.truck(name="load-7")
    assert named.id == "load-7" and named.positions[1].id == "load-7/1"
    before, events = w.env.entities.snapshot(), len(w.replay.events)
    with pytest.raises(ValueError, match="dock-D holds load-7"):
        w.truck()
    assert w.env.entities.snapshot() == before and len(w.replay.events) == events
    assert w.dock.truck is named
    for capacity in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="capacity must be an int of at least 1"):
            Truck(env=w.env, dock=w.dock, capacity=capacity)  # type: ignore[arg-type]
    other = DockWorld()
    with pytest.raises(ValueError, match="not a dock of this environment"):
        Truck(env=w.env, dock=other.dock, capacity=1)
    assert len(w.replay.events) == events


def test_a_truck_leaves_with_its_pallets() -> None:
    w = DockWorld(vehicles=2)
    truck = w.truck(capacity=2)
    first, second = w.drop(0, truck.positions[0]), w.drop(1, truck.positions[1])
    w.env.run()
    mark = len(w.replay.events)
    pallets = truck.depart()
    assert pallets == (first.pallet, second.pallet)
    tail = w.replay.events[mark:]
    assert [type(e) for e in tail] == [PalletRemoved, PalletRemoved, TruckDeparted, EntityRetired]
    assert [e.pallet for e in tail[:2]] == [first.pallet.id, second.pallet.id]
    departed = tail[2]
    assert departed.pallets == (first.pallet.id, second.pallet.id) and departed.dock == "dock-D"
    assert departed.deltas.ops == (("set", "dock-D", "truck", None),)
    assert tail[3].entity == "truck-0"
    assert w.dock.truck is None and "truck-0" not in w.env.entities.snapshot()
    assert w.env.entities.snapshot()["dock-D"]["truck"] is None
    assert not w.env.entities.is_live(truck) and all(pallet.holder is None for pallet in pallets)
    assert w.invariants.checked > 0
    again = w.truck(capacity=1)  # a new truck can arrive
    assert again.id == "truck-1" and w.dock.truck is again
    with pytest.raises(ValueError, match="left the dock already"):
        truck.depart()
    assert again.depart() == ()  # an empty truck leaves too
    assert w.dock.truck is None


def test_a_truck_cannot_depart_with_a_mission_or_a_vehicle_inside_or_a_request() -> None:
    """Nothing is removed, nothing is retired, nothing is emitted."""
    watching = Watching()
    w = DockWorld(vehicles=2, controller=watching)
    assert w.coordinator is not None and w.sink is not None
    truck = w.truck(capacity=2)

    def unchanged(message: str) -> None:
        before, events = w.env.entities.snapshot(), len(w.replay.events)
        with pytest.raises(ValueError, match=message):
            truck.depart()
        assert w.env.entities.snapshot() == before and len(w.replay.events) == events
        assert w.env.entities.is_live(truck) and w.dock.truck is truck

    mission = w.drop(0, truck.positions[0])  # confirmed: the position is reserved
    unchanged(f"{mission.id} has reserved truck-0/0")
    w.env.run(until=5.0)  # travelling in: still reserved
    unchanged(f"{mission.id} has reserved truck-0/0")
    w.env.run(until=10.0)  # the pallet is in the truck, the vehicle on its way out
    assert truck.inside is w.agvs[0] and truck.positions[0].state is PositionState.OCCUPIED
    unchanged("v0 is inside")
    w.env.run()
    assert truck.inside is None
    second = w.drop(1, truck.positions[1])
    w.env.run()
    assert second.concluded_at is not None and len(truck.pallets()) == 2
    request = w.coordinator.request(second.pallet, w.sink.positions[0])
    assert isinstance(request, TransportRequest) and second.pallet.request is request
    unchanged(f"{second.pallet.id} has the open request {request.id}")
    assert len(truck.pallets()) == 2  # not even the pallet before it was removed
    w.coordinator.cancel(request)
    assert truck.depart() == (mission.pallet, second.pallet)


def test_a_position_with_an_exit_reservation_blocks_the_departure() -> None:
    w = DockWorld()
    truck = w.truck()
    mission = w.drop(0, truck.positions[0])
    w.env.run()
    taker = FakeMission("mission-x")  # a pick-up is refused, so only a direct reservation makes an exit
    truck.positions[0].reserve_exit(taker)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="mission-x has reserved truck-0/0"):
        truck.depart()
    truck.positions[0].release_exit(taker, "revoked")  # type: ignore[arg-type]
    assert truck.depart() == (mission.pallet,)


def test_a_mission_into_a_departed_trucks_position_is_refused() -> None:
    w = DockWorld(vehicles=2)
    truck = w.truck()
    first = w.drop(0, truck.positions[0])
    w.env.run()
    assert first.concluded_at == 12.0
    truck.depart()
    before, events = w.env.entities.snapshot(), len(w.replay.events)
    with pytest.raises(InvalidDecision) as refused:
        w.drop(1, truck.positions[1])
    assert refused.value.rule == "holder_retired"
    assert w.env.entities.snapshot() == before and len(w.replay.events) == events


def test_a_stock_dispatch_slot_proposes_nothing_into_a_departed_truck() -> None:
    """A request whose destination is a truck that has departed: ``first_free`` answers None for the retired holder,
    so ``NearestIdle`` leaves the request open instead of proposing a mission the fleet refuses (``holder_retired``)."""
    w = DockWorld(controller=Controller(dispatch=NearestIdle()))
    assert w.coordinator is not None
    truck = w.truck()
    w.drop(0, truck.positions[0])
    w.env.run()
    truck.depart()
    view = w.coordinator.view
    assert view.first_free(truck) is None and view.first_free(truck.positions[1], w.agvs[0]) is None
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    request = w.coordinator.request(pallet, truck)
    w.env.run()
    assert request.open and request.mission is None and w.agvs[0].queue == ()


# --- the dock ----------------------------------------------------------------------------------------------------


def test_the_dock_is_a_service_node_before_any_truck_arrives() -> None:
    w = DockWorld(dock_at="N", sink=False)
    node = w.dock.node
    assert node.id == "N" and w.dock.service_nodes() == frozenset({node})
    assert node in w.fleet.service_nodes  # computed at activation, before the truck
    truck = w.truck()
    assert node in w.fleet.service_nodes and truck.service_nodes() == frozenset({node})


def test_the_state_of_a_dock() -> None:
    w = DockWorld(length=13.6)
    assert w.env.entities.snapshot()["dock-D"] == {
        "$kind": "dock",
        "truck": None,
        "length": 13.6,
        "width": 2.0,
        "label": "dock-D",
    }
    assert "dock-D" in repr(w.dock) and "'D'" in repr(w.dock)
    truck = w.truck()
    assert "truck-0" in repr(truck) and "capacity=2" in repr(truck)
    assert (w.dock.length, w.dock.width) == (13.6, 2.0)


@pytest.mark.parametrize("field", ["length", "width"])
@pytest.mark.parametrize("value", [0.0, -1.0, math.nan, math.inf, True, "2"])
def test_the_bed_of_a_dock_is_finite_and_positive(field: str, value: Any) -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("D", 0.0, 0.0)], [])))
    with pytest.raises(ValueError, match=f"{field} must be finite and positive"):
        Dock(env=env, name="dock-D", node=env.layout.node("D"), **{field: value})


def test_the_node_of_a_dock_is_pending_until_the_layout_is_prepared_and_read_only() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("D", 0.0, 0.0)], [])))
    dock = Dock(env=env, name="dock-D", node=env.layout.node("D"))
    assert "unbound" in repr(dock)
    with pytest.raises(LayoutNotReady):
        dock.node
    env.layout.prepare()
    assert dock.node.id == "D"
    with pytest.raises(Exception, match="read-only"):
        dock.node = dock.node  # type: ignore[misc]


# --- the outline -------------------------------------------------------------------------------------------------


def dock_bundle(points: dict[str, tuple[float, float]], links: tuple[tuple[str, str], ...], **options: Any) -> Any:
    env = Environment()
    nodes = {name: Node(name, x, y) for name, (x, y) in points.items()}
    env.layout.set_network(
        Explicit(LayoutGraph(nodes.values(), [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in links]))
    )
    Dock(env=env, name="dock-D", node=env.layout.node("D"), length=12.0, width=2.0, **options)
    return env.layout.prepare().bundle


def outline(bundle: Any) -> list[tuple[float, float]]:
    return [(corner[0], corner[1]) for corner in bundle["targets"]["dock-D"]["outline"]]


def test_a_dock_whose_only_neighbour_lies_to_the_west_is_outlined_towards_the_east() -> None:
    bundle = dock_bundle({"D": (0.0, 0.0), "N": (-5.0, 0.0)}, (("D", "N"),))
    assert bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == "layered-v3"
    assert bundle["targets"]["dock-D"]["node_ids"] == ("D",)
    assert outline(bundle) == [(0.0, -1.0), (12.0, -1.0), (12.0, 1.0), (0.0, 1.0)]
    placement = bundle["resolved"]["placements"]["dock-D"]
    assert tuple(placement["position"]) == (6.0, 0.0, 0.0) and placement["rotation"] == 0.0
    assert dict(placement["footprint"]) == {"width": 12.0, "depth": 2.0, "height": 0.0}
    bundle.check()
    assert LayoutBundle.from_dict(bundle.to_dict()).full_hash == bundle.full_hash


def test_the_direction_of_a_dock_is_away_from_the_network() -> None:
    def rotation(points: dict[str, tuple[float, float]], links: tuple[tuple[str, str], ...]) -> float:
        return dock_bundle(points, links)["resolved"]["placements"]["dock-D"]["rotation"]

    assert rotation({"D": (0.0, 0.0), "N": (5.0, 0.0)}, (("D", "N"),)) == 180.0  # a neighbour to the east
    assert rotation({"D": (0.0, 0.0), "N": (0.0, -5.0)}, (("D", "N"),)) == 90.0  # to the south
    assert rotation({"D": (0.0, 0.0), "N": (0.0, 5.0)}, (("D", "N"),)) == 270.0  # to the north
    assert rotation({"D": (0.0, 0.0), "N": (-1.0, -1.0)}, (("D", "N"),)) == pytest.approx(45.0)
    assert rotation({"D": (0.0, 0.0), "E": (3.0, 3.0)}, ()) == 90.0  # no neighbour: towards +y
    corners = outline(dock_bundle({"D": (0.0, 0.0), "N": (0.0, 5.0)}, (("D", "N"),)))
    assert corners == [(-1.0, 0.0), (-1.0, -12.0), (1.0, -12.0), (1.0, 0.0)]  # down from the node, across 2 m


# --- the battery, a plain model, a dock that is not one -----------------------------------------------------------


def test_an_emptied_battery_at_a_truck_fails_the_run_as_battery_depleted() -> None:
    """The second vehicle waits for the truck's lock, its idle power overdraws the battery, and the service that starts
    then accounts it as the travel does: the run fails ``battery_depleted``, not with a ``ValueError`` of the speed
    profile (a level of 0 gives it a speed of 0)."""
    w = DockWorld(
        vehicles=2,
        profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        idle_power=5.0,
        battery=40.0,
    )
    truck = w.truck(capacity=2)
    w.drop(0, truck.positions[0]), w.drop(1, truck.positions[1])
    with pytest.raises(RunFailure) as caught:
        w.env.run()
    assert caught.value.kind == "battery_depleted"
    assert dict(caught.value.diagnosis.detail or {})["cause"] == "idle"
    assert w.of(ServiceStarted, agv="v1") == []  # it never went in


def test_a_battery_at_exactly_zero_fails_the_run_at_a_truck() -> None:
    w = DockWorld(
        battery=40.0, profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0), observed=False
    )
    truck = w.truck()
    battery = w.agvs[0].battery
    assert battery is not None
    w.drop(0, truck.positions[0])
    battery.level = 0.0
    with pytest.raises(RunFailure) as caught:
        w.env.run()
    assert caught.value.kind == "battery_depleted"


def test_a_truck_loads_the_same_without_a_subscriber() -> None:
    results = []
    for observed in (True, False):
        w = DockWorld(observed=observed)
        assert w.env.wants(TruckArrived) is False or observed
        truck = w.truck(capacity=1)
        mission = w.drop(0, truck.positions[0])
        inside = w.sample((0.5, 1.5, 11.5, 12.5), lambda truck=truck: truck.inside)
        w.env.run()
        assert truck.depart() == (mission.pallet,) and w.dock.truck is None
        results.append(([(t, None if agv is None else agv.id) for t, agv in inside], mission.concluded_at))
    assert results[0] == results[1] == ([(0.5, None), (1.5, "v0"), (11.5, "v0"), (12.5, None)], 12.0)


def test_a_truck_needs_a_dock() -> None:
    w = DockWorld()
    for dock in (w.source, None, "dock-D"):
        with pytest.raises(ValueError, match="dock must be a Dock"):
            Truck(env=w.env, dock=dock, capacity=1)  # type: ignore[arg-type]


def test_a_dock_is_built_before_activation_but_a_truck_may_arrive_later() -> None:
    w = DockWorld()
    assert w.env.activated
    with pytest.raises(RuntimeError, match="Dock: a dock is built before activation"):
        Dock(env=w.env, name="late", node=w.env.layout.node("N"))
    assert w.truck(capacity=1).dock is w.dock  # a truck is built during the run


CHANGES: dict[str, Callable[[Any, Any], object]] = {
    "request": lambda w, _: w.coordinator.request(w.source.positions[1].pallet, w.sink),
    "cancel": lambda w, _: w.coordinator.cancel(w.coordinator.requests[0]),
    "create_pallet": lambda w, _: create_pallet(w.sink.positions[0], SKU_A),
    "remove_pallet": lambda w, _: remove_pallet(w.source.positions[1].pallet),
    "truck": lambda w, _: w.truck(),
    "depart": lambda w, truck: truck.depart(),
}
"""Each call that changes the model and is no command of a fleet; none breaks a rule where the test makes it."""


@pytest.mark.parametrize("observed", [False, True], ids=["unheard", "recorded"])
@pytest.mark.parametrize("change", CHANGES)
def test_a_change_by_a_subscriber_is_refused_and_changes_nothing(change: str, observed: bool) -> None:
    """Refused whether or not anybody listens to the events of the call; made again after the run, it succeeds."""
    w = DockWorld(vehicles=3, controller=Watching(), observed=observed)
    assert w.coordinator is not None and w.sink is not None
    w.coordinator.request(w.source.pallets()[0], w.sink)
    truck = w.truck() if change == "depart" else None

    def state() -> tuple[Any, ...]:
        return (w.env.entities.snapshot(), live_pallets(w.env), w.coordinator.requests, w.dock.truck)  # type: ignore[union-attr]

    unchanged: list[bool] = []

    def react(event: AgvMoveStarted) -> None:
        before = state()
        with pytest.raises(RuntimeError, match=r"a subscriber only observes.*env\.at_settle"):
            CHANGES[change](w, truck)
        unchanged.append(state() == before)

    w.env.bus.subscribe(react, (AgvMoveStarted,))
    w.drop(2, w.sink.positions[3])
    w.env.run()
    assert unchanged == [True]
    before = state()
    CHANGES[change](w, truck)
    assert state() != before
