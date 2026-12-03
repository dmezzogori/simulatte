"""Fleet, vehicle, request and mission events (spec §6.4, S6; design §5.3 to §5.5, §5.9): every mutation of the
``agv``, ``fleet``, ``coordinator`` and ``buffer`` state has an event whose deltas carry it.

Mutation sites (functions of ``mission.py`` unless another file is named) and the event whose deltas carry each:

``agv`` state

==========  ========================================================================  ==============================
field       site                                                                      event
==========  ========================================================================  ==============================
node        ``agv.py`` ``AGV.__init__``: created at a node already bound (the node's   ``agv.placed`` (node ``agvs``)
            ``agvs`` gains the AGV; its own ``node`` is in its ``entity.created``)
node        ``agv.py`` ``current_node`` setter: direct assignment                     ``agv.placed``
node        ``travel.py`` ``_end_segment``: ``agv._relocate(next_node)`` after the     ``agv.move_ended``
            travel timeout
state       ``agv.py`` ``AGV.transition_to``, the only writer; every transition of    ``agv.state_changed``
            the executor (missions, moves, charges) and of the travel executor goes
            through it
battery     ``travel.py``: ``AGV._drain_move`` after the segment, so position and     ``agv.move_ended``
            battery change in one event
battery     ``charging.py`` ``recharge``: ``battery.recharge``; ``swap``:              ``agv.battery_changed``
            ``battery.level = capacity``; a service's drain
pallet      ``pallet.py`` ``Position._take`` at the end of a pick-up, ``_place`` at   ``pallet.moved``
            the end of a drop-off
queue       ``fleet.py`` ``Fleet.assign``: the mission joins the queue                 ``mission.confirmed``
queue       ``fleet.py`` ``Fleet.revoke``: the mission leaves the queue                ``mission.revoked``
mission     ``MissionExecutor`` start: the mission leaves the queue and is the         ``mission.started``
            vehicle's ``mission``
mission     each state of the mission (``mission.wire()``)                            ``mission.state_changed``
mission     the end of the mission: null                                              ``mission.concluded``
mission     a give-up: null, and the mission back at the head of the queue            ``mission.state_changed``
                                                                                      (``gave_up``)
motion      ``travel.py`` ``_start_segment``: once the claim covering it is granted  ``agv.move_started``
motion      ``travel.py`` ``_end_segment``                                            ``agv.move_ended``
heading     ``travel.py`` ``_end_segment``: the chord of the arc traversed            ``agv.move_ended``
heading     ``agv.py`` ``current_node`` setter: unknown (None) after placement       ``agv.placed``
(none)      ``travel.py``: an interrupted travel comes to rest (no state changes)     ``agv.move_interrupted``
fleet       ``fleet.py`` ``Fleet.__init__``: ``agv.fleet = self``                      ``fleet.agv_added``
==========  ========================================================================  ==============================

``coordinator`` state: ``requests`` gains a request in ``Coordinator.request`` (``request.opened``) and loses it in
``Coordinator.cancel`` and the round's ``Assign`` that serves it (``request.closed``, reason ``cancelled`` or
``assigned``). ``decision.applied`` changes no state.

``buffer`` state (``pallet.py``): ``pallets`` and ``skus`` change at ``create_pallet`` (``pallet.created``), the
pick-up and the drop-off (``pallet.moved``) and ``remove_pallet`` (``pallet.removed``); ``reserved`` and ``exits`` at
the reservations of a mission (``position.reserved``, ``position.released``).

``fleet`` state: ``pending`` is always empty for a ``Fleet``; the traffic counters change with the traffic events.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.events import DomainEvent, apply_deltas
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.builders import build_simple_system
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.events import (
    AgvPlaced,
    AgvStateChanged,
    FleetAgvAdded,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    MissionStarted,
    MissionStateChanged,
    RequestClosed,
    RequestOpened,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.policies import NearestIdle
from simulatte.layout import LayoutError

from tests.intralogistics.test_entities import SKU_A, _agv_type, _line_graph
from tests.intralogistics.traffic_support import declare

FLEET_KINDS = frozenset({"agv", "fleet", "coordinator", "buffer", "order"})
"""The kinds :class:`FleetReplay` compares by default; ``order`` while the old layer's tests use it (Task 18)."""


class FleetReplay:
    """Applies the deltas of every domain event and compares the replayed state of `kinds` with the live registry.

    By default the ``agv``, ``fleet``, ``coordinator`` and ``buffer`` entities are compared (and ``order``, while the
    old layer's tests use this class); ``test_resource_events.py`` compares every kind.
    """

    def __init__(self, env: Environment, kinds: frozenset[str] = FLEET_KINDS) -> None:
        self.env = env
        self.kinds = kinds
        self.state: dict[str, dict[str, Any]] = {}
        self.events = 0
        self.types: list[str] = []
        env.bus.subscribe(self, "*")

    def view(self, state: dict[str, Any]) -> dict[str, Any]:
        return {entity: dict(fields) for entity, fields in state.items() if fields["$kind"] in self.kinds}

    def __call__(self, event: DomainEvent) -> None:
        apply_deltas(self.state, event.deltas)
        assert self.view(self.state) == self.view(self.env.entities.snapshot()), event
        self.events += 1
        self.types.append(event.type_name)


# --- the scenarios -----------------------------------------------------------------------------------------

ISLAND = Node(id="ISLAND", x=100.0, y=100.0)


def _fleet(env: Environment, *, capacity: int = 2) -> tuple[Coordinator, Fleet, AGV, Buffer, Buffer]:
    """The line OUT - C1 - C2 - IN plus an unreachable ISLAND; one vehicle at C1; the source WH-A (`capacity`
    positions, pick 1.0) at OUT and the sink WH-B (put 1.0) at IN; a coordinator whose dispatch slot is
    ``NearestIdle``."""
    nodes, _ = _line_graph()
    graph = LayoutGraph([*nodes, ISLAND], [Arc(source=a, target=b) for a, b in zip(nodes, nodes[1:], strict=False)])
    world = declare(env, graph)
    source = Buffer(env=env, name="WH-A", node=world.ref("OUT"), capacity=capacity, source=[SKU_A], pick_time=1.0)
    sink = Buffer(env=env, name="WH-B", node=world.ref("IN"), capacity=2, sink=True, put_time=1.0)
    agv = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("C1"))
    fleet = Fleet(env=env, graph=world.graph, vehicles=[agv])
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))
    return coordinator, fleet, agv, source, sink


def _request(coordinator: Coordinator, source: Buffer, sink: Buffer) -> TransportRequest:
    pallet = source.available(SKU_A)
    assert pallet is not None
    return coordinator.request(pallet, sink)


# Timeline of one transfer: C1 -> OUT ends at 4.5, the pick-up (pick 1.0, load 1.0) at 6.5, OUT -> IN at 16.03, the
# drop-off (put 1.0, unload 1.0) at 18.03.

ONE_TRANSFER = [
    (0, "request.opened", "request-0"),
    (0, "position.reserved", "WH-A/0"),
    (0, "position.reserved", "WH-B/0"),
    (0, "mission.confirmed", "mission-0"),
    (0, "request.closed", "assigned"),
    (0, "decision.applied", "assign"),
    (0, "mission.started", "mission-0"),
    (0, "mission.state_changed", "unloaded_travel"),
    (0, "agv.state_changed", "UNLOADED_TRAVEL"),
    (0, "agv.routed", "travel"),
    (0, "agv.move_started", "agv-0"),
    (4.5, "agv.move_ended", "OUT"),
    (4.5, "mission.state_changed", "picking_up"),
    (4.5, "agv.state_changed", "SERVICE"),
    (6.5, "position.released", "WH-A/0"),
    (6.5, "pallet.moved", "agv-0"),
    (6.5, "pallet.created", "WH-A/0"),
    (6.5, "mission.state_changed", "loaded_travel"),
    (6.5, "agv.state_changed", "LOADED_TRAVEL"),
    (6.5, "agv.routed", "travel"),
    (6.5, "agv.move_started", "agv-0"),
    (10.012562814070352, "agv.move_ended", "C1"),
    (10.012562814070352, "agv.move_started", "agv-0"),
    (12.525125628140703, "agv.move_ended", "C2"),
    (12.525125628140703, "agv.move_started", "agv-0"),
    (16.032688442211054, "agv.move_ended", "IN"),
    (16.032688442211054, "mission.state_changed", "dropping_off"),
    (16.032688442211054, "agv.state_changed", "SERVICE"),
    (18.032688442211054, "position.released", "WH-B/0"),
    (18.032688442211054, "pallet.moved", "WH-B/0"),
    (18.032688442211054, "pallet.removed", "pallet-0"),
    (18.032688442211054, "mission.state_changed", "concluded"),
    (18.032688442211054, "mission.concluded", "mission-0"),
    (18.032688442211054, "agv.state_changed", "IDLE"),
]
"""The events of one transfer after activation (time, type, the field that tells it apart)."""


KEYS = {
    "request.opened": "request",
    "request.closed": "reason",
    "decision.applied": "decision",
    "position.reserved": "position",
    "position.released": "position",
    "mission.confirmed": "mission",
    "mission.started": "mission",
    "mission.state_changed": "state",
    "mission.concluded": "mission",
    "pallet.created": "position",
    "pallet.moved": "target",
    "pallet.removed": "pallet",
    "agv.state_changed": "state",
    "agv.routed": "reason",
    "agv.move_started": "agv",
    "agv.move_ended": "node",
}
"""The field that tells each event of :data:`ONE_TRANSFER` apart."""


def test_the_events_of_one_transfer() -> None:
    """Every event of one transfer, each replayed against the live snapshot (acceptance record, Task 14, lists the
    events that moved within their instant against 0.18.0's order)."""
    env = Environment(debug=True)
    replay = FleetReplay(env)
    coordinator, fleet, agv, source, sink = _fleet(env)
    env.activate()
    seen: list[DomainEvent] = []
    env.bus.subscribe(seen.append, "*")
    request = _request(coordinator, source, sink)
    env.run()
    assert [(e.t, e.type_name, getattr(e, KEYS[e.type_name])) for e in seen] == ONE_TRANSFER
    assert replay.events > len(ONE_TRANSFER)
    assert request.mission is not None and request.mission.concluded_at == 18.032688442211054
    assert agv.state is AGVState.IDLE and fleet.current(agv) is None and coordinator.requests == ()


# --- every site of a request and a mission -----------------------------------------------------------------


def _delivered(env: Environment) -> None:
    coordinator, _, _, source, sink = _fleet(env)
    env.activate()
    _request(coordinator, source, sink)
    env.run()


def _cancelled(env: Environment) -> None:
    coordinator, _, _, source, sink = _fleet(env)
    env.activate()
    coordinator.cancel(_request(coordinator, source, sink))
    env.run()


def _revoked(env: Environment) -> None:
    """A second mission queued behind the first by the fleet's command, then revoked before it starts."""
    coordinator, fleet, agv, source, sink = _fleet(env)
    env.activate()
    _request(coordinator, source, sink)
    env.run(until=1.0)
    current = fleet.current(agv)
    pallet = source.available(SKU_A)
    assert current is not None and pallet is not None
    queued = fleet.assign(pallet, sink.positions[1], agv, after=current)
    fleet.revoke(queued)
    env.run()


SITES: list[Any] = [
    pytest.param(
        _delivered,
        [
            ("request.opened", None),
            ("mission.confirmed", None),
            ("request.closed", "assigned"),
            ("mission.started", None),
            ("mission.state_changed", "started"),
            ("mission.state_changed", "arrived"),
            ("mission.state_changed", "picked_up"),
            ("mission.state_changed", "arrived"),
            ("mission.state_changed", "dropped_off"),
            ("mission.concluded", None),
        ],
        id="delivered",
    ),
    pytest.param(_cancelled, [("request.opened", None), ("request.closed", "cancelled")], id="cancelled"),
    pytest.param(
        _revoked, [("mission.confirmed", None), ("mission.confirmed", None), ("mission.revoked", None)], id="revoked"
    ),
]


@pytest.mark.parametrize(("scenario", "expected"), SITES)
def test_every_request_and_mission_site_emits(
    scenario: Callable[[Environment], None], expected: list[tuple[str, str | None]]
) -> None:
    env = Environment(debug=True)
    replay = FleetReplay(env)  # the live state equals the replay at every event
    seen: list[DomainEvent] = []
    env.bus.subscribe(seen.append, (RequestOpened, RequestClosed, MissionConfirmed, MissionStarted))
    env.bus.subscribe(seen.append, (MissionStateChanged, MissionRevoked, MissionConcluded))
    scenario(env)
    sites = [(e.type_name, getattr(e, "reason", None)) for e in seen]
    remaining = iter(sites)
    assert all(site in remaining for site in expected), sites  # in this order
    assert replay.events > 0
    for event in seen:
        fields = {(op[1], op[2]) for op in event.deltas.ops}
        owner = "coordinator-0" if event.type_name.startswith("request.") else "agv-0"
        assert fields and all(entity == owner for entity, _ in fields), event


def test_the_sites_cover_every_reason() -> None:
    """The reasons of the scenarios, and that each is documented on its event; ``gave_up`` is in
    ``test_missions.py::test_a_given_up_travel_returns_its_mission_and_restarts_after_the_delay`` and ``left`` (a
    holder's leaving phase) in ``test_services.py``."""
    reasons = {reason for param in SITES for _, reason in param.values[1] if reason is not None}
    assert reasons == {"assigned", "cancelled", "started", "arrived", "picked_up", "dropped_off"}
    documented = (RequestClosed.__doc__ or "") + (MissionStateChanged.__doc__ or "")
    assert all(f'``"{reason}"``' in documented for reason in reasons)


def test_the_vehicle_holds_its_mission_from_start_to_conclusion() -> None:
    """``mission.confirmed`` appends the mission to the vehicle's ``queue``, ``mission.started`` moves it to its
    ``mission`` and ``mission.concluded`` clears it."""
    env = Environment(debug=True)
    FleetReplay(env)
    links: list[DomainEvent] = []
    env.bus.subscribe(links.append, (MissionConfirmed, MissionStarted, MissionConcluded))
    _delivered(env)
    confirmed, started, ended = links
    mission = confirmed.mission
    assert confirmed.deltas.ops == (("insert", "agv-0", "queue", 0, mission),)
    assert [op[:3] for op in started.deltas.ops] == [("remove", "agv-0", "queue"), ("set", "agv-0", "mission")]
    assert ended.deltas.ops == (("set", "agv-0", "mission", None),)


# --- open requests (T4) ------------------------------------------------------------------------------------


def test_open_requests_replay_at_intermediate_cursors() -> None:
    """Three requests for one vehicle: the coordinator's ``requests`` replays from the initial state at every cursor;
    ``request.opened`` and ``request.closed`` replace 0.18.0's ``fleet.pending_changed``."""
    env = Environment(debug=True)
    coordinator, fleet, agv, source, sink = _fleet(env, capacity=3)
    requests = [coordinator.request(position.pallet, sink) for position in source.positions if position.pallet]
    env.layout.prepare()  # binds the nodes and places the vehicle: prelude events, part of the initial state

    def view(state: Any) -> dict[str, Any]:
        return {entity: dict(fields) for entity, fields in state.items() if fields["$kind"] in FLEET_KINDS}

    log: list[tuple[DomainEvent, dict[str, Any]]] = []
    env.bus.subscribe(lambda event: log.append((event, view(env.entities.snapshot()))), "*")
    env.activate()
    initial = {entity: dict(fields) for entity, fields in env.initial_state.items()}
    assert initial[coordinator.id]["requests"] == tuple(request.id for request in requests)
    env.run()
    assert all(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in requests)

    for cursor in range(len(log)):  # seek: replay from the initial state up to each cursor
        state = {entity: dict(fields) for entity, fields in initial.items()}
        for event, _ in log[: cursor + 1]:
            apply_deltas(state, event.deltas)
        assert view(state) == log[cursor][1], (cursor, log[cursor][0])

    closed = [(e.t, e.request, e.reason) for e, _ in log if isinstance(e, RequestClosed)]
    assert [(request, reason) for _, request, reason in closed] == [(r.id, "assigned") for r in requests]
    assert [t for t, _, _ in closed][0] == 0
    # A request is open until the round that assigns it; the snapshot after its closing no longer has it.
    second = next(i for i, (e, _) in enumerate(log) if isinstance(e, RequestClosed) and e.request == requests[1].id)
    assert list(log[second][1][coordinator.id]["requests"]) == [requests[2].id]


# --- owners, states, placement -----------------------------------------------------------------------------


@pytest.mark.parametrize("after_activation", [False, True])
def test_agv_fleet_owner_set_on_fleet_construction(after_activation: bool) -> None:
    env = Environment(debug=True)
    replay = FleetReplay(env)
    world = declare(env, _line_graph()[1])  # the network is declared before activation (ruling T4-a)
    shared = _agv_type()  # one type per fleet (W29)
    agvs = [AGV(env=env, agv_type=shared, initial_node=world.ref(node)) for node in ("C1", "C2")]
    if after_activation:
        env.activate()
    assert [replay.state[agv.id]["fleet"] for agv in agvs] == [None, None]
    added: list[FleetAgvAdded] = []
    env.bus.subscribe(added.append, (FleetAgvAdded,))
    fleet = Fleet(env=env, graph=world.graph, vehicles=agvs)

    assert [(e.fleet, e.agv) for e in added] == [(fleet.id, agv.id) for agv in agvs]
    assert [e.deltas.ops for e in added] == [(("set", agv.id, "fleet", fleet.id),) for agv in agvs]
    assert [replay.state[agv.id]["fleet"] for agv in agvs] == [fleet.id, fleet.id]
    assert all(agv.fleet is fleet for agv in agvs)
    assert all(e.ordinal is None for e in added)


def test_direct_transition_to_emits() -> None:
    env = Environment(debug=True)
    FleetReplay(env)
    agv = AGV(env=env, agv_type=_agv_type())  # no fleet
    changes: list[AgvStateChanged] = []
    env.bus.subscribe(changes.append, (AgvStateChanged,))
    agv.transition_to(AGVState.CHARGING)
    env.run(until=3)
    agv.transition_to(AGVState.CHARGING)  # re-entering the same state is a transition too
    agv.transition_to(AGVState.IDLE)

    assert [(e.t, e.agv, e.state, e.previous) for e in changes] == [
        (0, agv.id, "CHARGING", "IDLE"),
        (3, agv.id, "CHARGING", "CHARGING"),
        (3, agv.id, "IDLE", "CHARGING"),
    ]
    assert changes[0].deltas.ops == (("set", agv.id, "state", "CHARGING"),)


@pytest.mark.parametrize("after_activation", [False, True])
def test_agv_placed_at_bound_node_and_on_direct_assignment(after_activation: bool) -> None:
    """Node ``agvs`` replay matches when an AGV is created at a bound node or moved by assignment (carried T14)."""
    env = Environment(debug=True)
    replay = FleetReplay(env, FLEET_KINDS | {"node"})  # free traffic: no reservations to replay
    world = declare(env, _line_graph()[1])  # the network is declared before activation (ruling T4-a)
    first = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("OUT"))
    if after_activation:
        env.activate()
    Fleet(env=env, graph=world.graph, vehicles=[first])
    env.layout.prepare()  # binds the nodes and places the first AGV (done already when activated)
    placed: list[AgvPlaced] = []
    env.bus.subscribe(placed.append, (AgvPlaced,))

    second = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("OUT"))  # node already bound: placed at once
    end = world.node("IN")
    with pytest.raises(LayoutError, match="exact canonical"):  # a node outside the network
        second.current_node = Node(id="LOOSE", x=0.0, y=0.0)
    second.current_node = end
    second.current_node = end  # unchanged: no event
    second.current_node = None
    third = AGV(env=env, agv_type=_agv_type(), initial_node=None)  # created without a node: placed by assignment
    third.current_node = world.node("C1")

    assert [(e.agv, e.node, e.previous) for e in placed] == [
        (second.id, "OUT", None),
        (second.id, "IN", "OUT"),
        (second.id, None, "IN"),
        (third.id, "C1", None),
    ]
    assert placed[0].deltas.ops == (("set", second.id, "node", "OUT"), ("insert", "OUT", "agvs", 1, second.id))
    assert placed[1].deltas.ops == (
        ("set", second.id, "node", "IN"),
        ("remove", "OUT", "agvs", second.id),
        ("insert", "IN", "agvs", 0, second.id),
    )
    assert replay.state["OUT"]["agvs"] == (first.id,)
    assert replay.state["C1"]["agvs"] == (third.id,)


# --- replay over a busy run --------------------------------------------------------------------------------


def test_replay_equals_live_at_every_event_fleet() -> None:
    env = Environment(seed=5, debug=True)
    replay = FleetReplay(env)  # subscribed before any entity exists: the prelude is replayed too
    system = build_simple_system(env, n_agvs=2, agv_battery_capacity=120.0)
    skus = system.source.source
    early = [system.transfer(sku) for sku in skus]
    doomed = system.transfer()
    system.coordinator.cancel(doomed)
    for i in range(8):
        env.run(until=10.0 + 15.0 * i)
        request = system.transfer(skus[i % len(skus)])
        if i == 3:
            system.coordinator.cancel(request)
    env.run(until=145.0)  # vehicle-0 has charged and is on its rest move off the station, N2 -> N1
    agv = system.agvs[0]
    assert system.fleet.moving(agv)
    pallet = system.source.available(skus[0])
    position = next(p for p in system.sink.positions if p.pallet is None and p.reserved_by is None)
    assert pallet is not None
    system.fleet.assign(pallet, position, agv)  # the move is cut short where the vehicle can stop (W47)
    env.run(until=400)

    types = set(replay.types)
    assert {
        "fleet.agv_added",
        "request.opened",
        "request.closed",
        "decision.applied",
        "mission.confirmed",
        "mission.started",
        "mission.state_changed",
        "mission.concluded",
        "pallet.created",
        "pallet.moved",
        "pallet.removed",
        "position.reserved",
        "position.released",
        "agv.state_changed",
        "agv.move_started",
        "agv.move_ended",
        "agv.move_interrupted",
        "agv.battery_changed",
        "charging.started",
        "parking.reserved",
    } <= types
    assert replay.view(replay.state) == replay.view(env.entities.snapshot())
    assert all(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in early)
    assert not doomed.open and doomed.mission is None
    assert replay.events > 300
