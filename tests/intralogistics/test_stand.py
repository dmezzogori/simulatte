"""The stand: one position at one node, the generic place where a pallet is handed over (design §5.2)."""

from __future__ import annotations

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.events import PalletCreated, PositionReserved
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import PositionState, create_pallet
from simulatte.intralogistics.stand import Stand
from simulatte.layout import Explicit, LayoutBundle, LayoutError, LayoutNotReady
from simulatte.layout.identity import hashes
from tests.intralogistics.pallet_support import SKU_A, PalletInvariants, builder_type
from tests.intralogistics.traffic_support import FullReplay

BUFFER_ONLY_FULL_HASH = "6caf838b503b24b7ed877382d667527badddf0bb1fa29aedc7ce1f39a21f28ae"


class Line:
    """A two-node lane S to T, one vehicle at S, a pick-up holder at S (a stand or a source buffer) and a sink at T."""

    def __init__(self, *, stand: bool, observed: bool = True) -> None:
        env = self.env = Environment(debug=True)
        self.replay = FullReplay(env) if observed else None
        self.invariants = PalletInvariants(env) if observed else None
        s, t = Node("S", 0.0, 0.0), Node("T", 10.0, 0.0)
        env.layout.set_network(Explicit(LayoutGraph([s, t], [Arc(s, t, bidirectional=True)])))
        ref = env.layout.node
        self.agv = AGV(
            env=env, agv_type=builder_type(load_time=1.0, unload_time=2.0), agv_id="v0", initial_node=ref("S")
        )
        self.holder: Stand | Buffer
        if stand:
            self.holder = Stand(env=env, name="ST", node=ref("S"))
        else:
            self.holder = Buffer(env=env, name="SRC", node=ref("S"), capacity=1, source=[SKU_A], pick_time=0.0)
        self.sink = Buffer(env=env, name="SNK", node=ref("T"), capacity=1, sink=True)
        self.fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[self.agv])
        env.activate()

    def mission(self) -> Mission:
        if isinstance(self.holder, Stand):
            create_pallet(self.holder.position, SKU_A)
        pallet = self.holder.positions[0].pallet
        assert pallet is not None
        return self.fleet.assign(pallet, self.sink.positions[0], self.agv)


def test_a_mission_from_a_stand_concludes_when_the_same_one_from_a_source_buffer_does() -> None:
    results = []
    for stand in (True, False):
        line = Line(stand=stand)
        mission = line.mission()
        line.env.run()
        assert mission.concluded_at is not None and mission.concluded_at > 0
        results.append(mission.concluded_at)
        assert line.invariants is not None and line.invariants.checked > 0
    assert results[0] == results[1]


def test_the_stand_has_one_position_and_its_pallet() -> None:
    line = Line(stand=True)
    stand = line.holder
    assert isinstance(stand, Stand)
    assert stand.id == "ST" and stand.position.id == "ST/0" and stand.positions == (stand.position,)
    assert stand.pallet is None and stand.free_positions() == (stand.position,)
    state = line.env.entities.snapshot()["ST"]
    assert state["$kind"] == "stand" and state["capacity"] == 1
    assert [state[field] for field in ("pallets", "skus", "reserved", "exits")] == [{}, {}, {}, {}]
    pallet = create_pallet(stand.position, SKU_A)
    assert stand.pallet is pallet and stand.pallets() == (pallet,)
    assert line.env.entities.snapshot()["ST"]["pallets"] == {"ST/0": pallet.id}
    assert "ST" in repr(stand) and "'S'" in repr(stand)


def test_a_stand_is_a_service_node_with_the_base_time_only() -> None:
    line = Line(stand=True)
    stand = line.holder
    assert isinstance(stand, Stand)
    assert stand.service_nodes() == frozenset({stand.node}) and stand.node.id == "S"
    pallet = create_pallet(stand.position, SKU_A)
    assert stand.check_reachable(stand.position, line.agv, "pick_up") is None
    assert stand.approach(stand.position, "pick_up") == ()
    service = stand.service(stand.position, pallet, line.agv, "pick_up")
    assert (service.extra, service.before, service.after, service.leave) == (0.0, None, None, None)
    assert stand.service_time(line.agv.agv_type, stand.position, "drop_off") == 0.0
    assert stand.service_lock(stand.position) is None


def test_creating_a_pallet_on_an_occupied_stand_raises_and_changes_nothing() -> None:
    line = Line(stand=True)
    stand = line.holder
    assert isinstance(stand, Stand)
    first = create_pallet(stand.position, SKU_A)
    before = line.env.entities.snapshot()["ST"]
    with pytest.raises(ValueError, match="created at a free position"):
        create_pallet(stand.position, SKU_A)
    assert stand.pallet is first and line.env.entities.snapshot()["ST"] == before
    assert len(line.replay.of(PalletCreated)) == 1


def test_creating_a_pallet_on_a_reserved_stand_raises() -> None:
    line = Line(stand=True)
    stand = line.holder
    assert isinstance(stand, Stand)
    source = Buffer(env=line.env, name="EXTRA", node=line.env.layout.node("T"), capacity=1, initial={SKU_A: 1})
    mission = line.fleet.assign(source.positions[0].pallet, stand.position, line.agv)  # type: ignore[arg-type]
    assert stand.position.state is PositionState.RESERVED
    with pytest.raises(ValueError, match="free position"):
        create_pallet(stand.position, SKU_A)
    assert [e.position for e in line.replay.of(PositionReserved) if e.holder == "ST"] == ["ST/0"]
    assert mission.state.value == "unloaded_travel"


def test_a_stand_is_delivered_to_and_its_state_replays() -> None:
    line = Line(stand=True)
    stand = line.holder
    assert isinstance(stand, Stand)
    source = Buffer(env=line.env, name="EXTRA", node=line.env.layout.node("T"), capacity=1, initial={SKU_A: 1})
    pallet = source.positions[0].pallet
    assert pallet is not None
    mission = line.fleet.assign(pallet, stand.position, line.agv)
    line.env.run()
    assert mission.concluded_at is not None and stand.pallet is pallet
    assert line.env.entities.snapshot()["ST"]["skus"] == {"ST/0": "A"}


def test_a_model_with_a_stand_is_placed_beside_its_node_and_its_bundle_is_1_2_layered_v3() -> None:
    line = Line(stand=True)
    bundle = line.env.layout.prepare().bundle
    assert bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == "layered-v3"
    assert dict(bundle["targets"]["ST"])["kind"] == "stand" and bundle["targets"]["ST"]["node_ids"] == ("S",)
    # S is the west end of the lane: a 1 m footprint beside it, 1 m away from the node, away from the lane
    x, y = bundle["resolved"]["placements"]["ST"]["position"][:2]
    assert (x, y) == (-1.5, 0.0)
    bundle.check()
    again = LayoutBundle.from_dict(bundle.to_dict())
    again.check()
    assert again.schema_version == "1.2" and again.full_hash == bundle.full_hash


def test_the_same_model_without_the_stand_keeps_its_plan_1_hash() -> None:
    line = Line(stand=False)
    bundle = line.env.layout.prepare().bundle
    assert bundle.schema_version in ("1.0", "1.1") and bundle["algorithms"]["auto"] == "layered-v2"
    assert bundle.full_hash == BUFFER_ONLY_FULL_HASH
    with_stand = Line(stand=True).env.layout.prepare().bundle
    assert with_stand.full_hash != bundle.full_hash


def test_the_bundle_with_the_node_ids_of_the_stand_removed_is_refused() -> None:
    data = Line(stand=True).env.layout.prepare().bundle.to_dict()
    for section in (data["targets"]["ST"], data["auto"]["targets"]["ST"]):
        del section["node_ids"]
    data.update(hashes(data))
    with pytest.raises(LayoutError):
        LayoutBundle.from_dict(data)


def test_the_node_is_pending_until_the_layout_is_prepared_and_read_only() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("S", 0.0, 0.0)], [])))
    stand = Stand(env=env, name="ST", node=env.layout.node("S"))
    with pytest.raises(LayoutNotReady):
        _ = stand.node
    env.layout.prepare()
    with pytest.raises(LayoutError):
        stand.node = Node("S", 0.0, 0.0)  # type: ignore[misc]
    with pytest.raises(LayoutError):
        Stand(env=env, name="X", node=Node("S", 0.0, 0.0))  # type: ignore[arg-type]


def test_a_stand_is_built_before_activation() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("S", 0.0, 0.0)], [])))
    node = env.layout.node("S")
    env.activate()
    with pytest.raises(RuntimeError, match="Stand: a stand is built before activation"):
        Stand(env=env, name="late", node=node)
