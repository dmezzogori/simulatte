"""Services in phases (design W46): a holder's ``service`` returns the phases around the vehicle's base time and its
``service_lock`` may make the service exclusive; the mission and the vehicle go through them in a fixed order, a phase
drains the battery at its end, and the service events are emitted only for a service with a phase or a lock."""

from __future__ import annotations

import math
from typing import Any

import pytest
import simpy

from simulatte.entities import FieldSpec, StateSchema
from simulatte.environment import Environment
from simulatte.events import Deltas
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState, LiftSpeeds
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveStarted,
    MissionConcluded,
    MissionStateChanged,
    PalletMoved,
    ServiceEnded,
    ServicePhase,
    ServiceStarted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Operation, Pallet, Phase, Position, PositionState, Service
from simulatte.layout import Explicit
from simulatte.layout.binding import ComponentKind, register_kind

from tests.intralogistics.pallet_support import SKU_A, PalletInvariants, builder_type, line_world
from tests.intralogistics.traffic_support import FullReplay


class PhasedBuffer(Buffer):
    """A buffer whose pick-ups and drop-offs have the phases given, under one exclusive lock when `locked`."""

    def __init__(
        self, *, pick: Service | None = None, drop: Service | None = None, locked: bool = False, **options: Any
    ) -> None:
        super().__init__(**options)
        self.pick, self.drop = pick or Service(), drop or Service()
        self.lock = simpy.Resource(self.env, capacity=1) if locked else None

    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service:
        return self.pick if operation == "pick_up" else self.drop

    def service_lock(self, position: Position) -> simpy.Resource | None:
        return self.lock


class ServingBuffer(PhasedBuffer, kind="serving_buffer"):
    """A phased buffer that records which vehicle serves each position (``serving``, position id to vehicle id), set
    when the service starts and cleared when it ends, as plan 2's racks record theirs. Its deltas ride on the service
    events, whose declared touches do not name this kind: its worlds run without debug mode."""

    state_schema = StateSchema({**Buffer.state_schema, "serving": FieldSpec("str", collection="map")})

    def __init__(self, **options: Any) -> None:
        self.serving: dict[str, str] = {}
        super().__init__(**options)

    def snapshot(self) -> dict[str, Any]:
        return {**super().snapshot(), "serving": dict(self.serving)}

    def _begin_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        self.serving[position.id] = agv.id
        super()._begin_service(
            position, agv, mission, operation, deltas=Deltas.build().put(self.id, "serving", position.id, agv.id).done()
        )

    def _end_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        del self.serving[position.id]
        super()._end_service(
            position, agv, mission, operation, deltas=Deltas.build().delete(self.id, "serving", position.id).done()
        )


register_kind(ComponentKind("serving_buffer", nodes=("node",)))


class Services:
    """A world of one node ``S`` (``T`` beside it with `beyond`), a source buffer and a phased buffer on ``S`` (of the
    class `holder`), and vehicles on ``S`` with a load time of 1.0 and an unload time of 2.0, under free flow."""

    def __init__(
        self,
        *,
        drop: Service | None = None,
        pick: Service | None = None,
        locked: bool = False,
        vehicles: int = 1,
        battery: float = 100.0,
        beyond: bool = False,
        phased_source: bool = False,
        observed: bool = True,
        holder: type[PhasedBuffer] = PhasedBuffer,
        **changes: Any,
    ) -> None:
        env = self.env = Environment(debug=holder is PhasedBuffer)
        if observed:
            self.replay = FullReplay(env)
            self.invariants = PalletInvariants(env)
        s, t = Node("S", 0.0, 0.0), Node("T", 10.0, 0.0)
        graph = LayoutGraph([s, t], [Arc(s, t, bidirectional=True)]) if beyond else LayoutGraph([s], [])
        env.layout.set_network(Explicit(graph))
        ref = env.layout.node
        kind = builder_type(**{"load_time": 1.0, "unload_time": 2.0, "battery_capacity": battery, **changes})
        self.agvs = [AGV(env=env, agv_type=kind, agv_id=f"v{i}", initial_node=ref("S")) for i in range(vehicles)]
        if phased_source:
            self.source: Buffer = PhasedBuffer(
                env=env, name="SRC", node=ref("S"), capacity=2, source=[SKU_A], pick=pick
            )
        else:
            self.source = Buffer(env=env, name="SRC", node=ref("S"), capacity=2, source=[SKU_A])
        self.phased = holder(env=env, name="PH", node=ref("T" if beyond else "S"), capacity=2, drop=drop, locked=locked)
        self.fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=self.agvs)
        env.activate()

    def assign(self, index: int = 0) -> Mission:
        pallet = self.source.positions[index].pallet
        assert pallet is not None
        return self.fleet.assign(pallet, self.phased.positions[index], self.agvs[index])

    def of(self, *types: type[Any], **match: Any) -> list[Any]:
        return [
            e
            for e in self.replay.events
            if isinstance(e, types) and all(getattr(e, name) == value for name, value in match.items())
        ]

    def states(self, agv: AGV) -> list[tuple[float, str, str]]:
        from simulatte.intralogistics.events import AgvStateChanged

        return [(float(e.t), e.previous, e.state) for e in self.of(AgvStateChanged, agv=agv.id)]


def test_phases_around_the_base_time() -> None:
    w = Services(drop=Service(before=Phase("lift", 6.0), after=Phase("descent", 3.0)))
    mission = w.assign()
    (agv,) = w.agvs
    w.env.run()
    pallet = mission.pallet
    moves = [(float(e.t), e.target) for e in w.of(PalletMoved, pallet=pallet.id)]
    assert moves == [(1.0, agv.id), (9.0, "PH/0")]  # on board at 1.0, in the position at 9.0
    dropping = [float(e.t) for e in w.of(MissionStateChanged) if e.state == "dropping_off"]
    (started,) = w.of(ServiceStarted)
    assert dropping == [1.0] and (float(started.t), started.operation, started.position) == (1.0, "drop_off", "PH/0")
    assert [(float(e.t), e.phase, e.duration) for e in w.of(ServicePhase)] == [
        (1.0, "lift", 6.0),
        (7.0, "base", 2.0),
        (9.0, "descent", 3.0),
    ]
    assert w.phased.positions[0].state is PositionState.OCCUPIED and mission.dropped_off_at == 9.0
    (ended,) = w.of(ServiceEnded)
    (concluded,) = w.of(MissionConcluded)
    assert float(ended.t) == float(concluded.t) == mission.concluded_at == 12.0
    assert w.states(agv) == [(0.0, "IDLE", "SERVICE"), (12.0, "SERVICE", "IDLE")]
    assert not w.of(AgvMoveStarted)  # both travels have no arc


def test_leaving_is_a_timed_phase() -> None:
    w = Services(drop=Service(before=Phase("travel_in", 6.0, 6.0, loaded=True), leave=Phase("travel_out", 3.0, 6.0)))
    mission = w.assign()
    (agv,) = w.agvs
    w.env.run()
    levels = [(float(e.t), e.battery) for e in w.of(AgvBatteryChanged)]
    assert levels == [(7.0, 94.0), (12.0, 88.0)]  # the default depletion: one unit per metre
    (placed,) = [float(e.t) for e in w.of(PalletMoved) if e.target == "PH/0"]
    assert placed == 9.0
    states = [(float(e.t), e.state, e.reason) for e in w.of(MissionStateChanged)]
    assert states[-2:] == [(9.0, "leaving", "dropped_off"), (12.0, "concluded", "left")]
    assert mission.concluded_at == 12.0
    assert math.fsum(agv.state_durations.values()) == 12.0 == agv.state_durations[AGVState.SERVICE]


def test_a_lock_serialises_services() -> None:
    w = Services(drop=Service(before=Phase("lift", 6.0), after=Phase("descent", 3.0)), locked=True, vehicles=2)
    first, second = w.assign(0), w.assign(1)
    v0, v1 = w.agvs
    seen: list[Any] = []

    def look() -> Any:
        yield w.env.timeout(5.0)
        seen.append((v1.state, second.state.value))

    w.env.process(look())
    w.env.run()
    assert w.states(v1) == [
        (0.0, "IDLE", "SERVICE"),
        (1.0, "SERVICE", "OPERATIONAL_WAIT"),
        (12.0, "OPERATIONAL_WAIT", "SERVICE"),
        (23.0, "SERVICE", "IDLE"),
    ]
    assert seen == [(AGVState.OPERATIONAL_WAIT, "loaded_travel")]
    assert (first.concluded_at, second.concluded_at) == (12.0, 23.0)
    assert [(float(e.t), e.agv) for e in w.of(ServiceStarted)] == [(1.0, v0.id), (12.0, v1.id)]
    assert w.states(v0)[-1] == (12.0, "SERVICE", "IDLE")


def test_a_drain_in_a_phase_fails_the_run() -> None:
    """A drain beyond the level fails the run at the phase's end (cause ``service``). A phase may drain the battery to
    exactly 0; the travel that follows cannot start and fails the run there with the level unchanged (cause ``arc``),
    rather than stall: the rule of an empty battery at rest."""
    w = Services(drop=Service(before=Phase("travel_in", 6.0, 6.0, loaded=True)), battery=5.0)
    mission = w.assign()
    with pytest.raises(RunFailure) as failed:
        w.env.run()
    failure = failed.value
    assert failure.kind == "battery_depleted" and w.env.now == 7.0
    assert failure.diagnosis.detail is not None
    assert failure.diagnosis.detail["cause"] == "service" and failure.diagnosis.detail["mission"] == mission.id

    w = Services(
        pick=Service(after=Phase("descent", 3.0, 10.0, loaded=True)), battery=10.0, beyond=True, phased_source=True
    )
    w.assign()
    (agv,) = w.agvs
    with pytest.raises(RunFailure) as failed:
        w.env.run()
    failure = failed.value
    assert failure.kind == "battery_depleted" and w.env.now == 4.0
    assert failure.diagnosis.detail is not None and failure.diagnosis.detail["cause"] == "arc"
    assert agv.battery is not None and agv.battery.level == 0.0 and failure.diagnosis.detail["level"] == 0.0
    assert [(float(e.t), e.battery) for e in w.of(AgvBatteryChanged)] == [(4.0, 0.0)]
    assert not w.of(AgvMoveStarted)


def test_a_base_only_service_emits_no_service_event() -> None:
    """Plan 1's buffer missions: every expected time and event sequence of a mission between plain buffers."""
    w = line_world()
    agv = w.agvs["vehicle-0"]
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    w.env.run()
    assert not w.of(ServiceStarted, ServicePhase, ServiceEnded)
    assert (mission.picked_up_at, mission.concluded_at) == (6.5, 20.976315789473684)
    assert [e.state for e in w.of(MissionStateChanged)] == [
        "unloaded_travel",
        "picking_up",
        "loaded_travel",
        "dropping_off",
        "concluded",
    ]


def test_a_holder_records_its_service_through_the_service_hooks() -> None:
    """Review I3: the executor opens and closes a reported service through ``Holder._begin_service`` and
    ``_end_service``. A holder that records which vehicle serves a position changes that state at the start and at the
    end of the service, and supplies the deltas of ``service.started`` and ``service.ended``: the full replay holds at
    every event, and a run without subscribers changes the state at the same instants."""
    drop = Service(before=Phase("lift", 6.0), after=Phase("descent", 3.0))
    seen: dict[bool, list[tuple[float, dict[str, str]]]] = {}
    for observed in (True, False):
        w = Services(drop=drop, locked=True, holder=ServingBuffer, observed=observed)
        assert isinstance(w.phased, ServingBuffer)
        phased = w.phased
        w.assign()
        samples = seen[observed] = []

        def sample(phased: ServingBuffer = phased, samples: list[Any] = samples, env: Any = w.env) -> Any:
            for time in (0.5, 11.5, 12.5):
                yield env.timeout(time - env.now)
                samples.append((time, dict(phased.serving)))

        w.env.process(sample())
        w.env.run()
        if observed:
            (started,) = w.of(ServiceStarted)
            (ended,) = w.of(ServiceEnded)
            assert (float(started.t), float(ended.t)) == (1.0, 12.0)
            assert started.deltas.ops == (("put", "PH", "serving", "PH/0", "v0"),)
            assert ended.deltas.ops == (("delete", "PH", "serving", "PH/0"),)
            assert w.env.entities.snapshot()["PH"]["serving"] == {}
    assert seen[True] == seen[False] == [(0.5, {}), (11.5, {"PH/0": "v0"}), (12.5, {})]


def test_a_leave_on_a_pick_up_raises_naming_the_holder() -> None:
    w = Services(pick=Service(leave=Phase("out", 1.0)), phased_source=True)
    w.assign()
    with pytest.raises(ValueError, match="SRC"):
        w.env.run()


@pytest.mark.parametrize("value", [0.0, -1.0, math.nan, math.inf])
def test_lift_speeds_must_be_finite_and_positive(value: float) -> None:
    assert LiftSpeeds(1.0, 1.0, 1.0, 1.0).up_loaded == 1.0
    with pytest.raises(ValueError, match="finite and positive"):
        LiftSpeeds(1.0, value, 1.0, 1.0)
    assert builder_type(lift=LiftSpeeds(0.5, 1.0, 1.0, 1.0)).lift == LiftSpeeds(0.5, 1.0, 1.0, 1.0)


def test_a_service_without_base_time_or_subscribers_or_battery() -> None:
    """Without a base time the service goes from its ``before`` phase to the physical event at once; without a
    battery its phases drain nothing; a run without subscribers ends in the state of one with them."""
    drop = Service(before=Phase("travel_in", 6.0, 6.0, loaded=True), leave=Phase("travel_out", 3.0, 6.0))
    observed = Services(drop=drop, unload_time=0.0)
    observed.assign()
    observed.env.run()
    assert [(e.phase, float(e.t)) for e in observed.of(ServicePhase)] == [("travel_in", 1.0), ("travel_out", 7.0)]
    bare = Services(drop=drop, unload_time=0.0, observed=False)
    bare.assign()
    bare.env.run()
    assert bare.env.entities.snapshot() == observed.env.entities.snapshot()
    assert bare.agvs[0].battery is not None and bare.agvs[0].battery.level == 88.0
    batteryless = Services(drop=drop, battery_capacity=None)
    mission = batteryless.assign()
    batteryless.env.run()
    assert mission.concluded_at == 12.0 and not batteryless.of(AgvBatteryChanged)


def test_a_negative_energy_of_a_phase_raises_naming_the_type() -> None:
    w = Services(drop=Service(before=Phase("lift", 6.0, 1.0)), depletion_fn=lambda d, w, s: -1.0)
    w.assign()
    with pytest.raises(ValueError, match="depletion_fn returned -1.0 for the phase 'lift'"):
        w.env.run()
