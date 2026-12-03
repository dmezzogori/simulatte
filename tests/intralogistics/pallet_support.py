"""Support for the tests of pallets, positions, holders and the fleet of missions: a stand-in mission, the invariants
checked after every event (conservation, one pallet per position, every reservation owned by a live mission of a fleet)
and the worlds of the fleet's tests (the builder's five-node line declared by hand, with two buffers)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.fleet import Fleet, MissionRules
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Position, live_pallets
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.layout import Explicit

from tests.intralogistics.traffic_support import FullReplay

OVER = {"concluded", "revoked"}
"""The states of a mission that ended: a reservation it owns would be orphaned."""


@dataclass
class FakeMission:
    """A mission as the positions see it without a fleet: an id and a state (the tests of positions and holders)."""

    id: str
    state: str = "confirmed"


class PalletInvariants:
    """Asserts, after every domain event, that each live pallet is at exactly one position or on exactly one vehicle
    (``agv.pallet``), that the holder of each pallet agrees with the place that holds it, that a position holds at most
    one pallet, and that every reservation, entry or exit, has a live owner: a :class:`Mission` neither concluded nor
    revoked of a live fleet of the environment, or a :class:`FakeMission` that is not over in the tests of positions
    alone. ``checked`` counts the events checked."""

    def __init__(self, env: Environment) -> None:
        self.env = env
        self.checked = 0
        env.bus.subscribe(self, "*")

    def __call__(self, event: DomainEvent) -> None:
        env = self.env
        located: Counter[str] = Counter()
        live = env.entities.live()
        fleets = {id(entity) for entity in live if isinstance(entity, Fleet)}
        for entity in live:
            for position in getattr(entity, "positions", ()):
                assert isinstance(position, Position)
                self._position(position, located, fleets, event)
            if isinstance(entity, AGV) and entity.pallet is not None:
                carried = entity.pallet
                located[carried.id] += 1
                assert carried.holder is entity, (event, entity.id, carried)
        pallets = live_pallets(env)
        assert sorted(located) == sorted(pallet.id for pallet in pallets), (event, dict(located))
        assert all(count == 1 for count in located.values()), (event, dict(located))
        assert [pallet.id for pallet in pallets] == sorted(
            (pallet.id for pallet in pallets), key=lambda text: int(text.rsplit("-", 1)[1])
        ), "creation order"
        self.checked += 1

    @staticmethod
    def _position(position: Position, located: Counter[str], fleets: set[int], event: Any) -> None:
        pallet = position.pallet
        if pallet is not None:
            located[pallet.id] += 1
            assert pallet.holder is position, (event, position.id, pallet)
            assert position.reserved_by is None, (event, position.id)
        for owner in (position.reserved_by, position.exit_reserved_by):
            if owner is None:
                continue
            if isinstance(owner, FakeMission):
                assert owner.state not in OVER, (event, position.id, owner)
            else:
                assert isinstance(owner, Mission), (event, position.id, owner)
                assert owner.live and id(owner.fleet) in fleets, (event, position.id, owner)
        if position.exit_reserved_by is not None:
            assert pallet is not None, (event, position.id)


# The worlds of the fleet's tests


SKU_A = SKU("A", 1.0, 0.1)
LINE = ("WH_A_OUT", "N1", "N2", "N3", "WH_B_IN")
"""The builder's five-node line: ``WH_A_OUT(0,0) -- N1(5,0) -- N2(10,0) -- N3(15,0) -- WH_B_IN(20,0)``."""


def builder_type(**changes: Any) -> AGVType:
    """The builder's vehicle type: trapezoidal at 2 m/s and 1 m/s², slowed by its battery (the default), a battery of
    100, a load and an unload time of 1.0; `changes` replace fields."""
    fields: dict[str, Any] = {
        "name": "standard",
        "speed_profile": TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        "battery_capacity": 100.0,
        "weight_capacity": 500.0,
        "volume_capacity": 10.0,
        "load_time": 1.0,
        "unload_time": 1.0,
    }
    fields.update(changes)
    return AGVType(**fields)


@dataclass
class FleetWorld:
    """A fleet on the five-node line: the environment, the fleet, its vehicles by id, the source ``WH-A`` and the sink
    ``WH-B``, the other holders, areas and stations by name, the canonical nodes, a full replay and the pallet
    invariants."""

    env: Environment
    fleet: Fleet
    agvs: dict[str, AGV]
    source: Buffer
    sink: Buffer
    holders: dict[str, Any]
    areas: dict[str, ParkingArea]
    stations: dict[str, ChargingStation]
    nodes: dict[str, Node]
    replay: Any  # a FullReplay, or None for a run without subscribers
    invariants: Any  # PalletInvariants, or None
    log: list[tuple[Any, ...]] = field(default_factory=list)

    def of(self, *types: type[DomainEvent], **match: Any) -> list[Any]:
        """The events of `types` whose fields equal `match`."""
        return [
            event
            for event in self.replay.events
            if isinstance(event, types) and all(getattr(event, name, None) == value for name, value in match.items())
        ]

    def at(self, time: float, action: Callable[[], object]) -> None:
        """Call `action` at the absolute time `time`, from a process."""
        env = self.env

        def later() -> Any:
            yield env.timeout(time - env.now)
            action()

        env.process(later())

    def states(self, agv: str) -> list[tuple[float, str, str]]:
        """The state changes of `agv`: ``(time, previous, state)``."""
        from simulatte.intralogistics.events import AgvStateChanged

        return [(float(e.t), e.previous, e.state) for e in self.of(AgvStateChanged, agv=agv)]


def line_world(
    *,
    vehicles: Mapping[str, str] | None = None,
    agv_type: AGVType | None = None,
    levels: Mapping[str, float] | None = None,
    sides: Iterable[tuple[str, float, float, str]] = (),
    one_way: Iterable[tuple[str, float, float, str]] = (),
    holders: Callable[[Environment, Callable[[str], Any]], dict[str, Any]] | None = None,
    strays: Mapping[str, str] | None = None,
    areas: Mapping[str, tuple[str, int]] | None = None,
    stations: Mapping[str, tuple[str, int]] | None = None,
    controller: Callable[[Environment, Any], Any] | None = None,
    router: Any = None,
    rules: MissionRules | None = None,
    source_capacity: int = 2,
    activate: bool = True,
    observed: bool = True,
) -> FleetWorld:
    """The builder's five-node line declared by hand, with ``WH-A`` a source of ``A`` (capacity `source_capacity`,
    pick time 1.0) at ``WH_A_OUT`` and ``WH-B`` a sink (capacity 2, put time 1.0) at ``WH_B_IN``, and one fleet.

    `vehicles` maps each vehicle id to its start node (default ``vehicle-0`` at ``N1``); `levels` sets battery levels
    before anything is observed. `sides` adds two-way side nodes ``(id, x, y, attached to)``, `one_way` nodes with a
    single arc from them to the node named. `holders` builds further entities (buffers, facilities the fleet does not
    have) from the environment and a node-handle function; `strays` maps the ids of vehicles of no fleet to their start
    nodes (in ``agvs`` too); `areas` and `stations` map the fleet's facilities to ``(node, capacity)``. `controller`
    builds the traffic controller from the environment and the graph handle. The world is activated unless `activate`
    is false; without `observed` it has no subscriber (``replay`` and ``invariants`` are None)."""
    env = Environment(debug=True)
    nodes = {name: Node(name, 5.0 * i, 0.0) for i, name in enumerate(LINE)}
    arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in zip(LINE, LINE[1:])]
    for name, x, y, attached in sides:
        nodes[name] = Node(name, x, y)
        arcs.append(Arc(nodes[name], nodes[attached], bidirectional=True))
    for name, x, y, into in one_way:
        nodes[name] = Node(name, x, y)
        arcs.append(Arc(nodes[name], nodes[into], bidirectional=False))
    env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs)))
    ref = env.layout.node
    graph = env.layout.graph()
    kind = agv_type or builder_type()
    agvs = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(start))
        for name, start in (vehicles or {"vehicle-0": "N1"}).items()
    }
    for name, level in (levels or {}).items():
        battery = agvs[name].battery
        assert battery is not None
        battery.level = level
    others = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(start))
        for name, start in (strays or {}).items()
    }
    replay = FullReplay(env, from_snapshot=True) if observed else None
    invariants = PalletInvariants(env) if observed else None
    source = Buffer(env=env, name="WH-A", node=ref("WH_A_OUT"), capacity=source_capacity, source=[SKU_A], pick_time=1.0)
    sink = Buffer(env=env, name="WH-B", node=ref("WH_B_IN"), capacity=2, sink=True, put_time=1.0)
    extra = {} if holders is None else holders(env, ref)
    parking = {
        name: ParkingArea(env=env, name=name, node=ref(node), capacity=n) for name, (node, n) in (areas or {}).items()
    }
    chargers = {
        name: ChargingStation(env=env, name=name, node=ref(node), n_slots=n)
        for name, (node, n) in (stations or {}).items()
    }
    fleet = Fleet(
        env=env,
        graph=graph,
        vehicles=list(agvs.values()),
        parking_areas=list(parking.values()),
        charging_stations=list(chargers.values()),
        traffic_controller=None if controller is None else controller(env, graph),
        router=router,
        rules=rules,
    )
    if activate:
        env.activate()
    canonical = {node.id: node for node in env.layout.prepare().network.graph.nodes}
    return FleetWorld(
        env, fleet, {**agvs, **others}, source, sink, extra, parking, chargers, canonical, replay, invariants
    )
