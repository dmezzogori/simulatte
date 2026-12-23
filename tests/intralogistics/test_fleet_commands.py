"""The commands of a fleet: each validates completely before it changes anything and raises ``InvalidDecision`` with the
rule it breaks; the reservations and queues they make and undo; the hook of a layer above (``MissionRules``)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

import pytest

import simulatte.intralogistics.control as control
from simulatte.entities import Entity, StateSchema
from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import RULES, InvalidDecision, Trigger, register_rules
from simulatte.intralogistics.dock import Dock
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    MissionConfirmed,
    MissionRevoked,
    ParkingEntered,
    ParkingLeft,
    PositionReleased,
    PositionReserved,
)
from simulatte.intralogistics.fleet import Fleet, MissionRules
from simulatte.intralogistics.graph import LayoutGraph, Node
from simulatte.intralogistics.mission import Mission, MissionState
from simulatte.intralogistics.pallet import (
    POSITION_FIELDS,
    Holder,
    Operation,
    Pallet,
    Position,
    PositionState,
    remove_pallet,
)
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.stand import Stand
from simulatte.layout import Explicit
from simulatte.layout.binding import OnNode, node_input
from tests.intralogistics.pallet_support import SKU_A, FleetWorld, builder_type, line_world

SKU_B = SKU("B", 2.0, 0.2)

register_rules(["test_refused", "test_walled"])


class Walled(Buffer):
    """A sink whose positions no vehicle may reach to drop off (rule ``test_walled``)."""

    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None:
        return "test_walled" if operation == "drop_off" else None


class Refusing(MissionRules):
    """Refuses each command named in `refuse` once (rule ``test_refused``) and records its notifications, with their
    instants, in `log`, which the test may share with the events."""

    def __init__(self) -> None:
        self.refuse: set[str] = set()
        self.log: list[Any] = []

    def _check(self, command: str) -> str | None:
        if command in self.refuse:
            self.refuse.discard(command)
            return "test_refused"
        return None

    def check_assign(
        self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None
    ) -> str | None:
        return self._check("assign")

    def check_revoke(self, mission: Mission) -> str | None:
        return self._check("revoke")

    def check_replace(self, mission: Mission, pallet: Pallet) -> str | None:
        return self._check("replace")

    def check_charge(self, agv: AGV, station: ChargingStation) -> str | None:
        return self._check("charge")

    def confirmed(self, mission: Mission) -> None:
        self.log.append(("confirmed", mission.id, mission.state))

    def revoked(self, mission: Mission) -> None:
        self.log.append(("revoked", mission.id, mission.state))

    def replaced(self, mission: Mission, previous: Pallet) -> None:
        self.log.append(("replaced", mission.id, previous.id, mission.pallet.id))

    def charging(self, agv: AGV) -> None:
        self.log.append(("charging", agv.id, self.fleet_charging(agv)))

    def concluded(self, mission: Mission) -> None:
        self.log.append(("concluded", mission.id, mission.state))

    def departed(self, agv: AGV, node: Node) -> None:
        self.log.append(("departed", agv.id, node.id))

    def fleet_charging(self, agv: AGV) -> bool:
        fleet = agv.fleet
        assert isinstance(fleet, Fleet)
        return fleet.charging(agv)


def compatible(item: Pallet | Position) -> bool:
    """No pallet of ``B``, and no position of ``FAR``."""
    if isinstance(item, Position):
        return item.holder.id != "FAR"
    return item.sku != SKU_B


def extras(env: Environment, ref: Callable[[str], Any]) -> dict[str, Any]:
    """The holders and the facilities of no fleet that the rules need: on ``B2`` beside ``N2`` a sink ``OLD`` (retired
    by its test), ``FAR`` (incompatible), ``WALLED`` (unreachable to drop off), a second sink ``SINK2`` and a source
    of ``B``; ``ISLE`` on ``DEAD``, which no route reaches, holding one pallet; a parking area and a station of no
    fleet."""
    on_b2 = ref("B2")
    return {
        "OLD": Buffer(env=env, name="OLD", node=on_b2, capacity=1, sink=True),
        "FAR": Buffer(env=env, name="FAR", node=on_b2, capacity=1, sink=True),
        "WALLED": Walled(env=env, name="WALLED", node=on_b2, capacity=1, sink=True),
        "SINK2": Buffer(env=env, name="SINK2", node=on_b2, capacity=2, sink=True),
        "BSRC": Buffer(env=env, name="BSRC", node=on_b2, capacity=1, source=[SKU_B]),
        "ISLE": Buffer(env=env, name="ISLE", node=ref("DEAD"), capacity=2, initial={SKU_A: 1}),
        "OTHER-PA": ParkingArea(env=env, name="OTHER-PA", node=ref("X"), capacity=1),
        "OTHER-CS": ChargingStation(env=env, name="OTHER-CS", node=ref("X"), n_slots=1),
    }


def commands_world(**options: Any) -> tuple[FleetWorld, Refusing]:
    """The five-node line with ``WH-A`` (a source of ``A`` of three positions) and ``WH-B``; side nodes ``X`` (free),
    ``P`` (parking area ``PA``, one place), ``C`` (station ``CS``, one place), ``B2`` (holders) and ``DEAD`` (one arc,
    out of it; holder ``ISLE``, station ``DEAD-CS``); ``vehicle-0`` (level 100) and ``vehicle-1`` (level 50) on ``N1``
    and ``stray`` of no fleet; free flow; the fleet's rules refuse what the test asks."""
    options.setdefault("agv_type", builder_type(compatible=compatible))
    options.setdefault("levels", {"vehicle-1": 50.0})
    rules = Refusing()
    w = line_world(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N1"},
        strays={"stray": "N1"},
        sides=[("X", 5.0, 5.0, "N1"), ("P", 15.0, 5.0, "N3"), ("C", 0.0, 5.0, "WH_A_OUT"), ("B2", 10.0, -5.0, "N2")],
        one_way=[("DEAD", 15.0, -5.0, "N3")],
        holders=extras,
        areas={"PA": ("P", 1)},
        stations={"CS": ("C", 1), "DEAD-CS": ("DEAD", 1)},
        rules=rules,
        source_capacity=3,
        **options,
    )
    return w, rules


def pallet(w: FleetWorld, index: int, holder: str = "WH-A") -> Pallet:
    found = (w.source if holder == "WH-A" else w.holders[holder]).positions[index].pallet
    assert found is not None
    return found


def dest(w: FleetWorld, holder: str, index: int = 0) -> Position:
    return (w.sink if holder == "WH-B" else w.holders[holder]).positions[index]


def other_fleets_mission(w: FleetWorld) -> Mission:
    """A mission of another fleet of the environment, made without its commands."""
    other = Fleet(env=w.env, graph=w.env.layout.graph(), vehicles=[], name="other")
    return Mission(
        fleet=other,
        agv=w.agvs["stray"],
        pallet=pallet(w, 2),
        origin=w.source.positions[2],
        destination=dest(w, "SINK2"),
        after=None,
    )


@dataclass(frozen=True)
class Case:
    """A command refused with `rule`: `setup` brings the world to the state (valid commands), `act` makes the call."""

    command: str
    rule: str
    act: Callable[[FleetWorld, Any], object]
    setup: Callable[[FleetWorld], Any] = lambda w: None
    world: Callable[[], tuple[FleetWorld, Refusing]] = commands_world

    @property
    def id(self) -> str:
        return f"{self.command}-{self.rule}"


def started(w: FleetWorld) -> Mission:
    return w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), w.agvs["vehicle-0"])


def queued(w: FleetWorld) -> Mission:
    first = started(w)
    return w.fleet.assign(pallet(w, 1), dest(w, "WH-B", 1), w.agvs["vehicle-0"], after=first)


def refusing(command: str, then: Callable[[FleetWorld], Any] = lambda w: None) -> Callable[[FleetWorld], Any]:
    def setup(w: FleetWorld) -> Any:
        found = then(w)
        rules = w.fleet.rules
        assert isinstance(rules, Refusing)
        rules.refuse.add(command)
        return found

    return setup


def batteryless() -> tuple[FleetWorld, Refusing]:
    return commands_world(agv_type=builder_type(battery_capacity=None), levels={})


v0 = "vehicle-0"
v1 = "vehicle-1"

CASES = [
    # assign
    Case("assign", "unknown_vehicle", lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), w.agvs["stray"])),
    Case(
        "assign",
        "pallet_not_at_position",
        lambda w, removed: w.fleet.assign(removed, dest(w, "WH-B"), w.agvs[v0]),
        setup=lambda w: (lambda p: (remove_pallet(p), p)[1])(pallet(w, 2)),
    ),
    Case(
        "assign",
        "pallet_taken",
        lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "WH-B", 1), w.agvs[v1]),
        setup=started,
    ),
    Case("assign", "same_position", lambda w, _: w.fleet.assign(pallet(w, 0), w.source.positions[0], w.agvs[v0])),
    Case(
        "assign",
        "holder_retired",
        lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "OLD"), w.agvs[v0]),
        setup=lambda w: w.env.entities.retire(w.holders["OLD"]),
    ),
    Case(
        "assign", "destination_not_free", lambda w, _: w.fleet.assign(pallet(w, 0), w.source.positions[1], w.agvs[v0])
    ),
    Case("assign", "incompatible", lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "FAR"), w.agvs[v0])),
    Case(
        "assign",
        "incompatible",
        lambda w, _: w.fleet.assign(pallet(w, 0, "BSRC"), dest(w, "WH-B"), w.agvs[v0]),
    ),
    Case(
        "assign",
        "vehicle_charging",
        lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), w.agvs[v1]),
        setup=lambda w: w.fleet.charge(w.agvs[v1], w.stations["CS"]),
    ),
    Case(
        "assign",
        "vehicle_busy",
        lambda w, _: w.fleet.assign(pallet(w, 1), dest(w, "WH-B", 1), w.agvs[v0]),
        setup=started,
    ),
    Case(
        "assign",
        "queue_order",
        lambda w, first: w.fleet.assign(pallet(w, 1), dest(w, "WH-B", 1), w.agvs[v1], after=first),
        setup=started,
    ),
    Case("assign", "test_walled", lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "WALLED"), w.agvs[v0])),
    Case(
        "assign",
        "test_refused",
        lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), w.agvs[v0]),
        setup=refusing("assign"),
    ),
    Case("assign", "unreachable", lambda w, _: w.fleet.assign(pallet(w, 0), dest(w, "ISLE", 1), w.agvs[v0])),
    # revoke
    Case("revoke", "unknown_mission", lambda w, mission: w.fleet.revoke(mission), setup=other_fleets_mission),
    Case("revoke", "mission_started", lambda w, mission: w.fleet.revoke(mission), setup=started),
    Case("revoke", "test_refused", lambda w, mission: w.fleet.revoke(mission), setup=refusing("revoke", queued)),
    # replace_pallet
    Case(
        "replace_pallet",
        "unknown_mission",
        lambda w, mission: w.fleet.replace_pallet(mission, pallet(w, 0)),
        setup=other_fleets_mission,
    ),
    Case(
        "replace_pallet",
        "mission_started",
        lambda w, mission: w.fleet.replace_pallet(mission, pallet(w, 2)),
        setup=started,
    ),
    Case(
        "replace_pallet",
        "pallet_not_at_position",
        lambda w, state: w.fleet.replace_pallet(state[0], state[1]),
        setup=lambda w: (lambda mission, p: (remove_pallet(p), (mission, p))[1])(queued(w), pallet(w, 2)),
    ),
    Case(
        "replace_pallet", "pallet_taken", lambda w, mission: w.fleet.replace_pallet(mission, pallet(w, 0)), setup=queued
    ),
    Case(
        "replace_pallet",
        "incompatible",
        lambda w, mission: w.fleet.replace_pallet(mission, pallet(w, 0, "BSRC")),
        setup=queued,
    ),
    Case(
        "replace_pallet",
        "test_refused",
        lambda w, mission: w.fleet.replace_pallet(mission, pallet(w, 2)),
        setup=refusing("replace", queued),
    ),
    Case(
        "replace_pallet",
        "unreachable",
        lambda w, mission: w.fleet.replace_pallet(mission, pallet(w, 0, "ISLE")),
        setup=queued,
    ),
    # send
    Case("send", "unknown_vehicle", lambda w, _: w.fleet.send(w.agvs["stray"], w.nodes["X"], "rest")),
    Case("send", "vehicle_busy", lambda w, _: w.fleet.send(w.agvs[v0], w.nodes["X"], "rest"), setup=started),
    Case("send", "unknown_station", lambda w, _: w.fleet.send(w.agvs[v0], w.holders["OTHER-PA"], "rest")),
    Case("send", "unknown_station", lambda w, _: w.fleet.send(w.agvs[v0], w.holders["OTHER-CS"], "make_way")),
    Case("send", "same_node", lambda w, _: w.fleet.send(w.agvs[v0], w.nodes["N1"], "rest")),
    Case(
        "send",
        "parking_full",
        lambda w, _: w.fleet.send(w.agvs[v0], w.areas["PA"], "rest"),
        setup=lambda w: w.fleet.send(w.agvs[v1], w.areas["PA"], "rest"),  # a reservation counts
    ),
    Case("send", "unreachable", lambda w, _: w.fleet.send(w.agvs[v0], w.nodes["DEAD"], "make_way")),
    Case("send", "target_is_service_node", lambda w, _: w.fleet.send(w.agvs[v0], w.nodes["WH_B_IN"], "rest")),
    Case("send", "target_is_service_node", lambda w, _: w.fleet.send(w.agvs[v0], w.stations["CS"], "rest")),
    # charge
    Case("charge", "unknown_vehicle", lambda w, _: w.fleet.charge(w.agvs["stray"], w.stations["CS"])),
    Case("charge", "no_battery", lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["CS"]), world=batteryless),
    Case("charge", "vehicle_busy", lambda w, _: w.fleet.charge(w.agvs[v0], w.stations["CS"]), setup=started),
    Case(
        "charge",
        "vehicle_charging",
        lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["CS"], 0.9),
        setup=lambda w: (w.fleet.charge(w.agvs[v1], w.stations["CS"]), w.env.run(until=100.0)),  # charged, still there
    ),
    Case("charge", "unknown_station", lambda w, _: w.fleet.charge(w.agvs[v1], w.holders["OTHER-CS"])),
    Case("charge", "invalid_level", lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["CS"], 0.0)),
    Case("charge", "invalid_level", lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["CS"], 1.5)),
    Case("charge", "level_reached", lambda w, _: w.fleet.charge(w.agvs[v0], w.stations["CS"])),  # a level of 100
    Case("charge", "level_reached", lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["CS"], 0.5)),  # 50 of 100
    Case("charge", "test_refused", lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["CS"]), setup=refusing("charge")),
    Case("charge", "unreachable", lambda w, _: w.fleet.charge(w.agvs[v1], w.stations["DEAD-CS"])),
]


class Shelf(Holder, OnNode, Entity, kind="test_shelf"):
    """A holder derived from ``Holder`` directly."""

    state_schema = StateSchema(POSITION_FIELDS)

    def __init__(self, *, env: Environment, name: str, node: Any) -> None:
        self.env = env
        self._node, self._pending_node = node_input(env, node, component="Shelf", parameter="node")
        env.entities.attach(self, name=name)
        self.positions = (Position(self, 0, lambda: self.node),)

    def snapshot(self) -> dict[str, Any]:
        return {**self._positions_state(), "label": self.label}


@pytest.mark.parametrize(
    ("kind", "moment"),
    [
        (partial(Buffer, capacity=1), "before"),
        (partial(Buffer, capacity=1), "activating"),
        (partial(Buffer, capacity=1), "after"),
        (Stand, "activating"),
        (Dock, "activating"),
        (Shelf, "activating"),
        (Shelf, "after"),
    ],
)
def test_no_vehicle_is_sent_to_rest_at_a_holder_whenever_it_was_built(kind: Any, moment: str) -> None:
    """Built before activation, by an initializer that runs after the fleet's, or after activation, a holder makes its
    node a service node of the fleet."""
    w = line_world(activate=False)
    build = partial(kind, env=w.env, name="C", node=w.env.layout.node("N3"))
    if moment == "before":
        build()
    elif moment == "activating":
        w.env.on_activate(build)
    w.env.activate()
    if moment == "after":
        assert w.fleet.service_nodes == {w.source.node, w.sink.node}
        build()
    assert w.fleet.service_nodes == {w.source.node, w.sink.node, w.nodes["N3"]}
    with pytest.raises(InvalidDecision, match="^target_is_service_node: N3 is a service node"):
        w.fleet.send(w.agvs[v0], w.nodes["N3"], "rest")


def test_the_cases_cover_every_rule_of_the_commands() -> None:
    rules = {case.rule for case in CASES} - {"test_refused", "test_walled"}
    fleet_rules = set(control._FLEET_RULES)
    assert rules == fleet_rules
    assert fleet_rules <= RULES and {"test_refused", "test_walled"} <= control.RULES


def state(w: FleetWorld) -> tuple[Any, ...]:
    """What a refused command must leave as it was: the recorded state, the reservations and the queues."""
    positions = [
        (position.id, position.pallet, position.reserved_by, position.exit_reserved_by)
        for entity in w.env.entities.live()
        for position in getattr(entity, "positions", ())
    ]
    queues = {name: (agv.mission, agv.queue) for name, agv in w.agvs.items()}
    return (w.env.entities.snapshot(), positions, queues)


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_a_failed_check_changes_nothing(case: Case) -> None:
    """Each command refused with its rule changes nothing: the state, the reservations and the queues are as before
    and no event was emitted; the run then goes on under the full replay, which would find a change made without an
    event."""
    w, _ = case.world()
    given = case.setup(w)
    before, emitted = state(w), len(w.replay.events)
    with pytest.raises(InvalidDecision) as error:
        case.act(w, given)
    assert error.value.rule == case.rule and error.value.slot is None and error.value.rule in control.RULES
    assert str(error.value).startswith(f"{case.rule}: ")
    assert state(w) == before and len(w.replay.events) == emitted
    w.env.run(until=200.0)
    assert w.invariants.checked > 0


COMMANDS: dict[str, Callable[[FleetWorld, Mission], object]] = {
    "assign": lambda w, _: w.fleet.assign(pallet(w, 2), dest(w, "SINK2"), w.agvs[v0]),
    "revoke": lambda w, queued: w.fleet.revoke(queued),
    "replace_pallet": lambda w, queued: w.fleet.replace_pallet(queued, pallet(w, 2)),
    "send": lambda w, _: w.fleet.send(w.agvs[v0], w.nodes["X"], "rest"),
    "charge": lambda w, _: w.fleet.charge(w.agvs[v0], w.stations["CS"]),
}
"""Each command, given when ``vehicle-0`` parks and ``vehicle-1`` has a mission queued. Every one but ``send``, which
would find the vehicle busy, breaks no rule there."""


@pytest.mark.parametrize("digest", [False, True], ids=["unheard", "digest"])
@pytest.mark.parametrize(
    "controller",
    [None, lambda env, graph: ReservationController(env=env, graph=graph)],
    ids=["free_flow", "reservation"],
)
@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_from_a_subscriber_is_refused_and_changes_nothing(
    command: str, controller: Any, digest: bool
) -> None:
    """Refused before any other check, also when nobody listens to the events of the command; the state, the
    reservations and the queues are as before, and the vehicles finish what they had."""
    w = line_world(
        vehicles={v0: "N2", v1: "N1"},
        agv_type=builder_type(length=0.0),
        levels={v0: 50.0},
        sides=[("X", 5.0, 5.0, "N1"), ("P", 15.0, 5.0, "N3"), ("C", 0.0, 5.0, "WH_A_OUT")],
        holders=lambda env, ref: {"SINK2": Buffer(env=env, name="SINK2", node=ref("X"), capacity=1, sink=True)},
        areas={"PA": ("P", 1)},
        stations={"CS": ("C", 1)},
        controller=controller,
        source_capacity=3,
        activate=False,
        observed=False,
    )
    if digest:
        w.env.enable_digest()
    w.env.activate()
    first = w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), w.agvs[v1])
    second = w.fleet.assign(pallet(w, 1), dest(w, "WH-B", 1), w.agvs[v1], after=first)
    unchanged: list[bool] = []

    def react(event: ParkingEntered) -> None:
        before = state(w)
        with pytest.raises(RuntimeError, match=r"a subscriber only observes.*env\.at_settle"):
            COMMANDS[command](w, second)
        unchanged.append(state(w) == before)

    w.env.bus.subscribe(react, (ParkingEntered,))
    w.fleet.send(w.agvs[v0], w.areas["PA"], "rest")
    w.env.run()
    assert unchanged == [True]
    assert w.areas["PA"].parked == (w.agvs[v0],) and w.stations["CS"].available == 1
    assert first.state is second.state is MissionState.CONCLUDED


def test_the_error_keeps_its_rule_and_slot_through_a_copy() -> None:
    import copy
    import pickle

    error = InvalidDecision("pallet_taken", "taken", slot="dispatch")
    assert error.args == ("pallet_taken", "taken", "dispatch")
    plain = InvalidDecision("pallet_taken", "taken")
    assert (type(plain)(*plain.args).slot, plain.args) == (None, ("pallet_taken", "taken", None))
    with pytest.raises(TypeError, match="given once"):
        InvalidDecision("pallet_taken", "taken", "dispatch", slot="dispatch")
    # type(e)(*e.args) is SimPy's re-raise of a failed process
    for twin in (type(error)(*error.args), copy.copy(error), pickle.loads(pickle.dumps(error))):
        assert (twin.rule, twin.message, twin.slot, str(twin)) == (
            "pallet_taken",
            "taken",
            "dispatch",
            "pallet_taken: taken",
        )
    register_rules(["test_refused"])  # a second registration of a name is a no-op
    assert "test_refused" in control.RULES
    with pytest.raises(ValueError, match="non-empty string"):
        register_rules([""])
    assert len(Trigger) == 11  # WAY_FREED among them


def test_assign_then_revoke_in_one_instant_gives_both_reservations_back() -> None:
    """A mission revoked in the round in which it was confirmed (a coordinator keeps it ready)."""
    w, rules = commands_world()
    w.fleet._coordinator = _Ready()
    agv, p = w.agvs[v0], pallet(w, 0)
    origin, destination = w.source.positions[0], dest(w, "WH-B")
    mission = w.fleet.assign(p, destination, agv)
    assert (origin.exit_reserved_by, destination.reserved_by, agv.queue) == (mission, mission, (mission,))
    w.fleet.revoke(mission)
    assert (origin.exit_reserved_by, destination.reserved_by, agv.queue) == (None, None, ())
    assert destination.state is PositionState.FREE and mission.state is MissionState.REVOKED
    released = [(e.position, e.exit, e.reason) for e in w.of(PositionReleased)]
    assert released == [("WH-A/0", True, "revoked"), ("WH-B/0", False, "revoked")]
    assert [e.mission for e in w.of(MissionConfirmed)] == [e.mission for e in w.of(MissionRevoked)] == [mission.id]
    assert [entry[0] for entry in rules.log] == ["confirmed", "revoked"]
    w.env.run()
    assert not w.of(AgvMoveStarted)


def test_two_replacements_then_a_revoke_give_every_reservation_back_once() -> None:
    w, rules = commands_world()
    w.fleet._coordinator = _Ready()
    agv = w.agvs[v0]
    first, second, third = (pallet(w, i) for i in range(3))
    mission = w.fleet.assign(first, dest(w, "WH-B"), agv)
    w.fleet.replace_pallet(mission, second)
    w.fleet.replace_pallet(mission, third)
    assert (mission.pallet, mission.origin) == (third, w.source.positions[2])
    assert [p.exit_reserved_by for p in w.source.positions] == [None, None, mission]
    w.fleet.revoke(mission)
    reserved = [(e.position, e.exit) for e in w.of(PositionReserved)]
    released = [(e.position, e.exit, e.reason) for e in w.of(PositionReleased)]
    assert reserved == [("WH-A/0", True), ("WH-B/0", False), ("WH-A/1", True), ("WH-A/2", True)]
    assert released == [
        ("WH-A/0", True, "replaced"),
        ("WH-A/1", True, "replaced"),
        ("WH-A/2", True, "revoked"),
        ("WH-B/0", False, "revoked"),
    ]
    assert all(p.exit_reserved_by is None for p in w.source.positions) and dest(w, "WH-B").reserved_by is None
    assert [entry[:2] for entry in rules.log] == [
        ("confirmed", mission.id),
        ("replaced", mission.id),
        ("replaced", mission.id),
        ("revoked", mission.id),
    ]


def test_revoking_the_middle_of_a_queue_of_three_relinks_the_third_to_the_first() -> None:
    w, _ = commands_world()
    agv = w.agvs[v0]
    first = started(w)
    second = w.fleet.assign(pallet(w, 1), dest(w, "WH-B", 1), agv, after=first)
    third = w.fleet.assign(pallet(w, 2), dest(w, "SINK2"), agv, after=second)
    assert w.fleet.current(agv) is first and w.fleet.queue(agv) == (second, third)
    w.fleet.revoke(second)
    assert w.fleet.queue(agv) == (third,) and third.after is first
    w.env.run()
    assert first.state is third.state is MissionState.CONCLUDED and third.started_at == first.concluded_at


def test_send_to_a_full_parking_area_counts_a_reservation() -> None:
    w, _ = commands_world()
    area = w.areas["PA"]
    w.fleet.send(w.agvs[v1], area, "rest")
    assert (area.parked, area.reserved, area.available) == ((), (w.agvs[v1],), 0)
    with pytest.raises(InvalidDecision) as error:
        w.fleet.send(w.agvs[v0], area, "rest")
    assert error.value.rule == "parking_full"


def test_charge_to_a_level_already_reached_is_refused() -> None:
    w, _ = commands_world()
    with pytest.raises(InvalidDecision) as error:
        w.fleet.charge(w.agvs[v1], w.stations["CS"], 0.5)  # 50 of 100 reaches 0.5
    assert error.value.rule == "level_reached"
    w.fleet.charge(w.agvs[v1], w.stations["CS"], 0.51)
    assert w.fleet.charging(w.agvs[v1])


def test_a_retired_holder_is_no_destination() -> None:
    w, _ = commands_world()
    w.env.entities.retire(w.holders["OLD"])
    with pytest.raises(InvalidDecision) as error:
        w.fleet.assign(pallet(w, 0), dest(w, "OLD"), w.agvs[v0])
    assert error.value.rule == "holder_retired"


def test_a_fleet_of_two_vehicle_types_is_refused() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("A", 0.0, 0.0)], [])))
    vehicles = [
        AGV(env=env, agv_type=builder_type(name=name), agv_id=f"v-{name}", initial_node=env.layout.node("A"))
        for name in ("a", "b")
    ]
    with pytest.raises(ValueError, match="share one AGVType"):
        Fleet(env=env, graph=env.layout.graph(), vehicles=vehicles)
    assert all(agv.fleet is None for agv in vehicles)
    with pytest.raises(ValueError, match="lookahead_margin"):
        Fleet(env=env, graph=env.layout.graph(), vehicles=vehicles[:1], lookahead_margin=-1.0)


def test_a_vehicle_belongs_to_one_fleet() -> None:
    from simulatte.layout.errors import LayoutError

    w, _ = commands_world()
    with pytest.raises(LayoutError, match="already belongs"):
        Fleet(env=w.env, graph=w.env.layout.graph(), vehicles=[w.agvs[v0]])


class _Ready:
    """A coordinator that keeps every mission given to an idle vehicle ready, as its round does until its end."""

    def __init__(self) -> None:
        self.raised: list[Any] = []

    def raise_trigger(self, trigger: Any, subject: object | None = None) -> None:
        self.raised.append((trigger, subject))

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Any = ()) -> bool:
        self.raised.append(("make_way", agv, target))
        return True


def test_mission_rules_refuse_once_and_hear_each_applied_command_in_order() -> None:
    w, rules = commands_world()
    log = rules.log
    w.env.bus.subscribe(
        lambda event: log.append(("event", event.type_name, getattr(event, "agv", None))), (ParkingLeft, AgvMoveStarted)
    )
    v_0, v_1 = w.agvs[v0], w.agvs[v1]
    w.fleet.send(v_0, w.areas["PA"], "rest")
    rules.refuse.add("charge")
    with pytest.raises(InvalidDecision, match="test_refused"):
        w.fleet.charge(v_1, w.stations["CS"])
    w.fleet.charge(v_1, w.stations["CS"])
    w.env.run(until=10.0)
    assert w.areas["PA"].parked == (v_0,)
    for command in ("assign", "replace", "revoke"):
        rules.refuse.add(command)
    with pytest.raises(InvalidDecision, match="test_refused"):
        w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), v_0)
    first = w.fleet.assign(pallet(w, 0), dest(w, "WH-B"), v_0)
    second = w.fleet.assign(pallet(w, 1), dest(w, "WH-B", 1), v_0, after=first)
    with pytest.raises(InvalidDecision, match="test_refused"):
        w.fleet.replace_pallet(second, pallet(w, 2))
    w.fleet.replace_pallet(second, pallet(w, 2))
    with pytest.raises(InvalidDecision, match="test_refused"):
        w.fleet.revoke(second)
    w.fleet.revoke(second)
    w.env.run()
    notes = [entry for entry in log if entry[0] not in ("event", "departed")]
    assert notes == [
        ("charging", v_1.id, False),  # before the charge's own reservation
        ("confirmed", first.id, MissionState.CONFIRMED),  # applied, then it starts
        ("confirmed", second.id, MissionState.CONFIRMED),
        ("replaced", second.id, "pallet-1", "pallet-2"),
        ("revoked", second.id, MissionState.REVOKED),
        ("concluded", first.id, MissionState.CONCLUDED),
    ]
    # departed: once for every node a vehicle leaves, in the order the moves start, after parking.left on a parking node
    departures = [entry for entry in log if entry[0] == "departed"]
    moves = [(e.agv, e.from_node) for e in w.of(AgvMoveStarted)]
    assert [(agv, node) for _, agv, node in departures] == moves
    from_parking = [index for index, entry in enumerate(log) if entry[0] == "departed" and entry[2] == "P"]
    assert len(from_parking) == 1 and log[from_parking[0] - 1] == ("event", "parking.left", v_0.id)
