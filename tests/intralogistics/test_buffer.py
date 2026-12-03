"""The buffer: a holder with a capacity, an optional source or sink, and its layout binding (design §5.2, W23)."""

from __future__ import annotations

from typing import Any

import pytest

from simulatte.distributions import Uniform
from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.events import PalletCreated, PalletMoved, PalletRemoved
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.pallet import PositionState, Service, live_pallets
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.layout import LayoutError, LayoutNotReady
from simulatte.layout.types import placement_defaults
from tests.intralogistics.pallet_support import FakeMission, PalletInvariants
from tests.intralogistics.traffic_support import FullReplay, World, declare

A = SKU("A", 1.0, 1.0)
B = SKU("B", 2.0, 1.0)
AGV_TYPE = AGVType(
    name="t",
    speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
    battery_capacity=100.0,
    weight_capacity=100.0,
    volume_capacity=1.0,
)


def world(env: Environment) -> World:
    return declare(
        env, LayoutGraph([Node("X", 0.0, 0.0), Node("Y", 10.0, 0.0)], [Arc(Node("X", 0, 0), Node("Y", 10, 0))])
    )


def observed(*, debug: bool = True, seed: int = 0) -> tuple[Environment, World, FullReplay, PalletInvariants]:
    env = Environment(debug=debug, seed=seed)
    where = world(env)
    return env, where, FullReplay(env), PalletInvariants(env)


def test_a_source_of_two_skus_fills_every_position_in_turn() -> None:
    env, where, replay, invariants = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=3, source=(A, B))
    env.activate()
    assert [pallet.sku for pallet in buffer.pallets()] == [A, B, A]
    assert [pallet.id for pallet in live_pallets(env)] == ["pallet-0", "pallet-1", "pallet-2"]
    assert buffer.free_positions() == ()
    assert [event.position for event in replay.of(PalletCreated)] == ["WH/0", "WH/1", "WH/2"]
    assert env.entities.snapshot()["WH"]["skus"] == {"WH/0": "A", "WH/1": "B", "WH/2": "A"}
    assert env.entities.snapshot()["WH"]["capacity"] == 3
    env.run(until=1.0)
    assert invariants.checked > 0


def test_available_is_the_first_pallet_of_the_sku_without_an_exit_or_a_request() -> None:
    env, where, _, _ = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=3, source=(A, B))
    env.activate()
    first, second, third = buffer.pallets()
    assert buffer.available(A) is first and buffer.available(B) is second
    buffer.positions[0].reserve_exit(FakeMission("m-0"))
    assert buffer.available(A) is third
    buffer.positions[2].reserve_exit(FakeMission("m-1"))
    assert buffer.available(A) is None and buffer.available(B) is second
    assert buffer.available(SKU("C", 1.0, 1.0)) is None
    second._request = FakeMission("request-0")  # the coordinator's mark of an open request (Task 10)
    assert buffer.available(B) is None


def test_the_last_pallet_requested_twice_is_refilled_after_the_pick_up() -> None:
    env, where, replay, invariants = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=1, source=(A,))
    agv = AGV(env=env, agv_type=AGV_TYPE, agv_id="vehicle-0")
    env.activate()
    position = buffer.positions[0]
    pallet = buffer.available(A)
    assert pallet is not None
    mission = FakeMission("m-0")
    position.reserve_exit(mission)
    assert buffer.available(A) is None  # the second request at the same instant sees no pallet

    position._take(agv)
    buffer.picked_up(position, pallet)
    refilled = buffer.available(A)
    assert refilled is not None and refilled is not pallet and refilled.id == "pallet-1"
    assert refilled.holder is position and agv.pallet is pallet
    assert pallet.holder is agv
    types = [type(event) for event in replay.events if isinstance(event, (PalletMoved, PalletCreated))]
    assert types == [PalletCreated, PalletMoved, PalletCreated]  # the refill comes after the move of the pick-up
    mission.state = "concluded"
    assert invariants.checked > 0


def test_a_buffer_without_a_source_is_not_refilled() -> None:
    env, where, _, _ = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=1, initial={A: 1})
    agv = AGV(env=env, agv_type=AGV_TYPE, agv_id="vehicle-0")
    env.activate()
    pallet = buffer.positions[0]._take(agv)
    buffer.picked_up(buffer.positions[0], pallet)
    assert buffer.available(A) is None and buffer.free_positions() == buffer.positions


def test_a_sink_frees_its_position_at_the_end_of_the_drop_off() -> None:
    env, where, replay, invariants = observed()
    sink = Buffer(env=env, name="OUT", node=where.ref("Y"), capacity=1, sink=True)
    store = Buffer(env=env, name="WH", node=where.ref("X"), capacity=1, initial={A: 1})
    agv = AGV(env=env, agv_type=AGV_TYPE, agv_id="vehicle-0")
    env.activate()
    pallet = store.positions[0]._take(agv)
    mission = FakeMission("m-0")
    position = sink.positions[0]
    position.reserve(mission)
    position._place(pallet)
    assert position.state is PositionState.OCCUPIED  # between the physical event and the hook
    sink.dropped_off(position, pallet)
    assert position.state is PositionState.FREE and sink.free_positions() == (position,)
    assert live_pallets(env) == () and pallet.holder is None
    tail = [type(event) for event in replay.events[-2:]]
    assert tail == [PalletMoved, PalletRemoved]  # the removal comes after the move of the drop-off
    mission.state = "concluded"
    assert invariants.checked > 0


def test_a_buffer_that_is_not_a_sink_keeps_what_is_dropped_in_it() -> None:
    env, where, _, _ = observed()
    plain = Buffer(env=env, name="WH", node=where.ref("X"), capacity=1)
    other = Buffer(env=env, name="OT", node=where.ref("Y"), capacity=1, initial={A: 1})
    agv = AGV(env=env, agv_type=AGV_TYPE, agv_id="vehicle-0")
    env.activate()
    pallet = other.positions[0]._take(agv)
    plain.positions[0].reserve(FakeMission("m-0"))
    plain.positions[0]._place(pallet)
    plain.dropped_off(plain.positions[0], pallet)
    assert plain.pallets() == (pallet,)


def test_the_initial_pallets_fill_from_position_zero_in_mapping_order() -> None:
    env, where, replay, _ = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=4, initial={B: 1, A: 2})
    env.activate()
    assert [pallet.sku for pallet in buffer.pallets()] == [B, A, A]
    assert buffer.free_positions() == (buffer.positions[3],)
    assert [event.sku for event in replay.of(PalletCreated)] == ["B", "A", "A"]
    only_a = Buffer(env=env, name="W2", node=where.ref("Y"), capacity=3, initial={A: 2})
    assert [position.pallet is not None for position in only_a.positions] == [True, True, False]
    assert Buffer(env=env, name="W3", node=where.ref("Y"), capacity=2).pallets() == ()


def pick_and_put_streams(seed: int) -> tuple[list[float], list[float]]:
    env, where, _, _ = observed(seed=seed)
    buffer = Buffer(
        env=env,
        name="WH",
        node=where.ref("X"),
        capacity=1,
        initial={A: 1},
        pick_time=Uniform(1.0, 2.0),
        put_time=Uniform(3.0, 4.0),
    )
    env.activate()
    position, pallet = buffer.positions[0], buffer.positions[0].pallet
    assert pallet is not None
    draws = [
        (buffer.service(position, pallet, agv=None, operation=op).extra)
        for op in ("pick_up", "drop_off")
        for _ in range(3)
    ]  # type: ignore[arg-type]
    return draws[:3], draws[3:]


def test_the_streams_are_wh_pick_and_wh_put() -> None:
    picks, puts = pick_and_put_streams(5)
    assert (picks, puts) == pick_and_put_streams(5)  # same seed, same draws
    assert picks != pick_and_put_streams(6)[0]
    expected = Environment(seed=5)
    assert picks == [expected.rng("WH/pick").uniform(1.0, 2.0) for _ in range(3)]
    assert puts == [expected.rng("WH/put").uniform(3.0, 4.0) for _ in range(3)]
    assert all(1.0 <= draw <= 2.0 for draw in picks) and all(3.0 <= draw <= 4.0 for draw in puts)


def test_a_callable_time_is_opaque_and_called_with_the_pallet() -> None:
    env, where, _, _ = observed()
    seen: list[Any] = []

    def pick(pallet: Any) -> float:
        seen.append(pallet)
        return 2.5

    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=1, initial={A: 1}, pick_time=pick)
    env.activate()
    pallet = buffer.positions[0].pallet
    assert pallet is not None
    assert buffer.service(buffer.positions[0], pallet, None, "pick_up") == Service(extra=2.5)  # type: ignore[arg-type]
    assert seen == [pallet] and env.opaque_sampler_owners == ["WH"]


def test_service_returns_the_draw_as_extra_time_and_nothing_else() -> None:
    env, where, _, _ = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=1, initial={A: 1}, pick_time=1.5, put_time=0.25)
    env.activate()
    position, pallet = buffer.positions[0], buffer.positions[0].pallet
    assert pallet is not None
    pick = buffer.service(position, pallet, None, "pick_up")  # type: ignore[arg-type]
    put = buffer.service(position, pallet, None, "drop_off")  # type: ignore[arg-type]
    assert pick == Service(extra=1.5, before=None, after=None, leave=None)
    assert put == Service(extra=0.25)


def test_service_time_is_the_constant_time_and_a_sampled_one_has_none() -> None:
    env, where, _, _ = observed()
    constant = Buffer(env=env, name="C", node=where.ref("X"), capacity=1, pick_time=1.5, put_time=2)
    sampled = Buffer(
        env=env, name="S", node=where.ref("X"), capacity=1, pick_time=Uniform(1.0, 2.0), put_time=lambda p: 1.0
    )
    env.activate()
    assert constant.service_time(AGV_TYPE, constant.positions[0], "pick_up", load_weight=4.0) == 1.5
    assert constant.service_time(AGV_TYPE, constant.positions[0], "drop_off") == 2.0
    assert isinstance(constant.service_time(AGV_TYPE, constant.positions[0], "drop_off"), float)
    with pytest.raises(TypeError, match="S"):
        sampled.service_time(AGV_TYPE, sampled.positions[0], "pick_up")
    with pytest.raises(TypeError, match="S"):
        sampled.service_time(AGV_TYPE, sampled.positions[0], "drop_off")
    assert env.rng("S/pick").random() == Environment(seed=0).rng("S/pick").random()  # service_time drew nothing


def test_the_defaults_of_a_buffer() -> None:
    env, where, _, _ = observed()
    buffer = Buffer(env=env, name="WH", node=where.ref("X"), capacity=2)
    env.activate()
    position = buffer.positions[0]
    assert buffer.check_reachable(position, None, "pick_up") is None  # type: ignore[arg-type]
    assert buffer.approach(position, "pick_up") == () and buffer.lanes() == ()
    assert buffer.service_lock(position) is None
    assert buffer.service_nodes() == {buffer.node}
    assert buffer.capacity == 2 and repr(buffer) == "Buffer(name='WH', node='X', capacity=2)"


@pytest.mark.parametrize(
    "arguments",
    [
        {"capacity": 0},
        {"capacity": -1},
        {"capacity": 2.0},
        {"capacity": True},
        {"capacity": 2, "source": (A,), "sink": True},
        {"capacity": 2, "source": (A,), "initial": {A: 1}},
        {"capacity": 2, "initial": {A: 3}},
        {"capacity": 2, "initial": {A: 1, B: 2}},
        {"capacity": 2, "initial": {A: -1}},
        {"capacity": 2, "initial": {A: 1.5}},
        {"capacity": 2, "pick_time": -1.0},
        {"capacity": 2, "put_time": float("nan")},
        {"capacity": 2, "put_time": float("inf")},
        {"capacity": 2, "pick_time": True},
        {"capacity": 2, "put_time": False},
    ],
)
def test_an_invalid_constructor_argument_raises_and_attaches_nothing(arguments: dict[str, Any]) -> None:
    env = Environment()
    where = world(env)
    with pytest.raises(ValueError, match="WH"):
        Buffer(env=env, name="WH", node=where.ref("X"), **arguments)
    assert env.entities.live() == ()
    Buffer(env=env, name="WH", node=where.ref("X"), capacity=1)  # the name is free again


def test_a_buffer_bound_from_a_handle_has_its_node_once_the_layout_is_prepared() -> None:
    env = Environment()
    where = world(env)
    buffer = Buffer(env=env, name="WH", node=env.layout.node("X"), capacity=1)
    with pytest.raises(LayoutNotReady):
        buffer.node
    with pytest.raises(LayoutNotReady):
        buffer.positions[0].node
    assert "unbound" in repr(buffer)
    env.layout.prepare()
    assert buffer.node.id == "X" and buffer.positions[0].node is buffer.node
    assert buffer.node is where.node("X")
    with pytest.raises(LayoutError):
        buffer.node = where.node("Y")


def test_a_buffer_constructed_after_the_layout_is_final_takes_its_node_at_once() -> None:
    env = Environment()
    where = world(env)
    env.layout.prepare()
    assert Buffer(env=env, name="WH", node=where.ref("Y"), capacity=1).node.id == "Y"


def test_a_concrete_node_is_refused() -> None:
    env = Environment()
    world(env)
    with pytest.raises(LayoutError):
        Buffer(env=env, name="WH", node=Node("X", 0.0, 0.0), capacity=1)  # type: ignore[arg-type]


def test_a_buffer_is_placed_beside_its_node_like_a_facility() -> None:
    assert placement_defaults("buffer") == placement_defaults("warehouse")
    env = Environment()
    where = world(env)
    Buffer(env=env, name="WH", node=where.ref("Y"), capacity=1)
    bundle = env.layout.prepare().bundle
    assert bundle["targets"]["WH"]["node_ids"] == ("Y",)
    assert bundle["algorithms"]["auto"] == "layered-v2"
    # Y is the end of the lane from X: beside it, away from the network, by half its footprint and 1 m
    assert tuple(bundle["resolved"]["placements"]["WH"]["position"][:2]) == (11.5, 0.0)
    bundle.check()


def test_a_model_with_a_buffer_runs_and_replays_with_pallets_in_its_state() -> None:
    env, where, replay, invariants = observed()
    Buffer(env=env, name="WH", node=where.ref("X"), capacity=2, source=(A,))
    env.run(until=5.0)
    assert replay.of(PalletCreated) and invariants.checked > 0
    assert env.entities.snapshot()["WH"]["pallets"] == {"WH/0": "pallet-0", "WH/1": "pallet-1"}
