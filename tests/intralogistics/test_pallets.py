"""Pallets, positions and the defaults of a holder (design §5.1, §5.2)."""

from __future__ import annotations

import math

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.events import (
    PalletCreated,
    PalletMoved,
    PalletRemoved,
    PositionReleased,
    PositionReserved,
)
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.pallet import (
    Holder,
    Phase,
    PositionState,
    Service,
    create_pallet,
    live_pallets,
    remove_pallet,
)
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from tests.intralogistics.pallet_support import FakeMission, PalletInvariants
from tests.intralogistics.traffic_support import FullReplay, declare

A = SKU("A", 1.0, 1.0)
B = SKU("B", 2.0, 1.0)


class Rig:
    """Two buffers of two positions each on a two-node network, one vehicle, the invariants and the replay."""

    def __init__(self, *, debug: bool = True, observed: bool = True) -> None:
        self.env = env = Environment(debug=debug)
        world = declare(
            env, LayoutGraph([Node("N1", 0.0, 0.0), Node("N2", 10.0, 0.0)], [Arc(Node("N1", 0, 0), Node("N2", 10, 0))])
        )
        if observed:
            self.replay = FullReplay(env)
            self.invariants = PalletInvariants(env)
        self.left = Buffer(env=env, name="L", node=world.ref("N1"), capacity=2)
        self.right = Buffer(env=env, name="R", node=world.ref("N2"), capacity=2)
        agv_type = AGVType(
            name="t",
            speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
            battery_capacity=100.0,
            weight_capacity=100.0,
            volume_capacity=1.0,
        )
        self.agv = AGV(env=env, agv_type=agv_type, agv_id="vehicle-0")
        env.activate()


@pytest.fixture
def rig() -> Rig:
    return Rig()


def test_ids_and_creation_order(rig: Rig) -> None:
    first = create_pallet(rig.left.positions[1], A)
    second = create_pallet(rig.right.positions[0], B, tags={"order": "o-1", "n": 2})
    third = create_pallet(rig.left.positions[0], A)
    assert [pallet.id for pallet in (first, second, third)] == ["pallet-0", "pallet-1", "pallet-2"]
    assert live_pallets(rig.env) == (first, second, third)  # creation order, not position order
    assert [position.id for position in rig.left.positions] == ["L/0", "L/1"]
    assert first.holder is rig.left.positions[1] and first.sku is A and first.created_at == 0.0
    assert dict(second.tags) == {"order": "o-1", "n": 2} and dict(first.tags) == {}
    assert first.request is None
    assert rig.left.pallets() == (third, first)  # index order
    assert rig.left.pallets(B) == () and rig.right.pallets(B) == (second,)
    assert rig.left.free_positions() == ()
    assert rig.right.free_positions() == (rig.right.positions[1],)
    created = rig.replay.of(PalletCreated)
    assert [event.pallet for event in created] == ["pallet-0", "pallet-1", "pallet-2"]
    assert created[1].holder == "R" and created[1].position == "R/0" and created[1].sku == "B"


def test_the_ids_count_from_zero_in_each_environment() -> None:
    assert create_pallet(Rig().left.positions[0], A).id == create_pallet(Rig().left.positions[0], A).id == "pallet-0"


def test_creating_a_pallet_needs_a_free_position(rig: Rig) -> None:
    position = rig.left.positions[0]
    mission = FakeMission("m-0")
    position.reserve(mission)
    with pytest.raises(ValueError, match="L/0"):
        create_pallet(position, A)
    position.release(mission, "revoked")
    create_pallet(position, A)
    with pytest.raises(ValueError, match="L/0"):
        create_pallet(position, B)
    assert live_pallets(rig.env) == (position.pallet,)


def test_tags_must_be_wire_values(rig: Rig) -> None:
    with pytest.raises(TypeError):
        create_pallet(rig.left.positions[0], A, tags={"x": object()})
    assert rig.left.positions[0].state is PositionState.FREE and live_pallets(rig.env) == ()


def test_the_states_of_a_position(rig: Rig) -> None:
    position, mission = rig.left.positions[0], FakeMission("m-0")
    assert position.state is PositionState.FREE and position.pallet is None
    position.reserve(mission)
    assert position.state is PositionState.RESERVED and position.reserved_by is mission
    position.release(mission, "revoked")
    assert position.state is PositionState.FREE and position.reserved_by is None
    pallet = create_pallet(position, A)
    assert position.state is PositionState.OCCUPIED and position.pallet is pallet
    position.reserve_exit(mission)
    assert position.state is PositionState.OCCUPIED and position.exit_reserved_by is mission
    position.release_exit(mission, "revoked")
    assert position.exit_reserved_by is None
    assert [(e.mission, e.exit, e.reason) for e in rig.replay.of(PositionReleased)] == [
        ("m-0", False, "revoked"),
        ("m-0", True, "revoked"),
    ]
    assert [(e.position, e.exit) for e in rig.replay.of(PositionReserved)] == [("L/0", False), ("L/0", True)]
    assert rig.invariants.checked > 0


def test_illegal_reservations_raise_with_the_position_id(rig: Rig) -> None:
    free, reserved, occupied, exiting = (
        rig.left.positions[0],
        rig.left.positions[1],
        rig.right.positions[0],
        rig.right.positions[1],
    )
    owner, other = FakeMission("m-0"), FakeMission("m-1")
    reserved.reserve(owner)
    create_pallet(occupied, A)
    create_pallet(exiting, A)
    exiting.reserve_exit(owner)
    before = rig.replay.events[:]

    for call in (
        lambda: reserved.reserve(other),  # reserved already
        lambda: occupied.reserve(other),  # occupied
        lambda: free.release(owner, "revoked"),  # free
        lambda: reserved.release(other, "revoked"),  # not the owner
        lambda: occupied.release(owner, "revoked"),  # occupied
        lambda: free.reserve_exit(owner),  # free
        lambda: reserved.reserve_exit(owner),  # reserved, no pallet
        lambda: exiting.reserve_exit(other),  # an exit reservation already
        lambda: occupied.release_exit(owner, "revoked"),  # no exit reservation
        lambda: exiting.release_exit(other, "revoked"),  # not the owner
    ):
        with pytest.raises(ValueError, match=r"[LR]/[01]"):
            call()
    assert rig.replay.events == before  # a refused command changes and emits nothing
    assert (reserved.reserved_by, exiting.exit_reserved_by) == (owner, owner)


def test_take_and_place_move_the_pallet_and_end_the_reservations(rig: Rig) -> None:
    env, agv = rig.env, rig.agv
    source, target = rig.left.positions[0], rig.right.positions[1]
    pallet = create_pallet(source, A)
    mission = FakeMission("m-0")
    source.reserve_exit(mission)
    target.reserve(mission)

    assert source._take(agv) is pallet
    assert pallet.holder is agv and agv.pallet is pallet and source.state is PositionState.FREE
    assert source.exit_reserved_by is None and target.state is PositionState.RESERVED
    assert rig.left.pallets() == ()

    target._place(pallet)
    assert pallet.holder is target and agv.pallet is None and target.pallet is pallet
    assert target.state is PositionState.OCCUPIED and target.reserved_by is None
    assert rig.right.pallets() == (pallet,)

    released = rig.replay.of(PositionReleased)
    assert [(e.position, e.mission, e.exit, e.reason) for e in released] == [
        ("L/0", "m-0", True, "departed"),
        ("R/1", "m-0", False, "arrived"),
    ]
    moved = rig.replay.of(PalletMoved)
    assert [(e.pallet, e.source, e.target) for e in moved] == [
        ("pallet-0", "L/0", "vehicle-0"),
        ("pallet-0", "vehicle-0", "R/1"),
    ]
    # each physical event is the released reservation, then the move: conservation holds after each
    names = [type(event).__name__ for event in rig.replay.events]
    assert names[-4:] == ["PositionReleased", "PalletMoved", "PositionReleased", "PalletMoved"]
    assert live_pallets(env) == (pallet,)


def test_a_take_without_an_exit_reservation_ends_no_reservation(rig: Rig) -> None:
    pallet = create_pallet(rig.left.positions[0], A)
    rig.left.positions[0]._take(rig.agv)
    assert rig.replay.of(PositionReleased) == [] and rig.agv.pallet is pallet


def test_take_and_place_refuse_what_the_state_does_not_allow(rig: Rig) -> None:
    agv, free, held = rig.agv, rig.left.positions[0], rig.left.positions[1]
    with pytest.raises(ValueError, match="L/0"):
        free._take(agv)  # nothing to take
    pallet = create_pallet(held, A)
    other = create_pallet(rig.right.positions[0], B)
    held._take(agv)
    with pytest.raises(ValueError, match="vehicle-0"):
        rig.right.positions[0]._take(agv)  # the vehicle carries a pallet already
    with pytest.raises(ValueError, match="L/0"):
        free._place(pallet)  # not reserved
    free.reserve(FakeMission("m-0"))
    with pytest.raises(ValueError, match="pallet-1"):
        free._place(other)  # not on a vehicle
    assert free.state is PositionState.RESERVED and agv.pallet is pallet
    held.reserve(FakeMission("m-1"))
    held._place(pallet)
    with pytest.raises(ValueError, match="pallet-0"):
        free._place(pallet)  # on a position now


def test_a_place_refuses_a_pallet_its_vehicle_does_not_carry(rig: Rig) -> None:
    """``_place`` empties the vehicle's pallet: when the vehicle that holds the pallet carries another one, that one
    would be lost and the pallet left on the vehicle. The library never makes this state; the check names it."""
    agv, target = rig.agv, rig.right.positions[0]
    carried = create_pallet(rig.left.positions[0], A)
    rig.left.positions[0]._take(agv)
    other = create_pallet(rig.left.positions[1], B)
    target.reserve(FakeMission("m-0"))
    other._holder = agv  # the pallet says it is on the vehicle, the vehicle carries another
    with pytest.raises(ValueError, match="vehicle-0 does not carry pallet-1"):
        target._place(other)
    assert target.state is PositionState.RESERVED and agv.pallet is carried and not rig.replay.of(PalletMoved)[1:]


def script(rig: Rig) -> None:
    """Every command: a replacement, two physical moves, a removal and a creation with tags."""
    agv = rig.agv
    left, right = rig.left.positions, rig.right.positions
    m0, m1, m2 = FakeMission("m-0"), FakeMission("m-1"), FakeMission("m-2")
    p0 = create_pallet(left[0], A)
    p1 = create_pallet(left[1], B)
    left[0].reserve_exit(m0)
    right[0].reserve(m0)
    left[0].release_exit(m0, "replaced")  # m0 is replaced by m1 on the same pallet
    right[0].release(m0, "replaced")
    m0.state = "revoked"
    left[0].reserve_exit(m1)
    right[0].reserve(m1)
    left[0]._take(agv)
    right[0]._place(p0)
    m1.state = "concluded"
    left[1].reserve_exit(m2)
    right[1].reserve(m2)
    left[1]._take(agv)
    right[1]._place(p1)
    m2.state = "concluded"
    remove_pallet(p0)
    create_pallet(left[0], A, tags={"batch": 3})


def test_the_invariants_and_the_replay_hold_through_a_scripted_sequence(rig: Rig) -> None:
    script(rig)
    left, right = rig.left.positions, rig.right.positions
    assert live_pallets(rig.env) == (right[1].pallet, left[0].pallet)
    assert rig.invariants.checked >= 20
    assert rig.replay.of(PalletRemoved)[0].pallet == "pallet-0"
    assert sum(1 for e in rig.replay.of(PositionReleased) if e.reason == "replaced") == 2


def test_the_state_is_the_same_whether_or_not_anything_observes() -> None:
    watched, silent = Rig(), Rig(debug=False, observed=False)
    script(watched)
    script(silent)
    assert silent.env.entities.snapshot() == watched.env.entities.snapshot()
    assert [pallet.id for pallet in live_pallets(silent.env)] == [pallet.id for pallet in live_pallets(watched.env)]


def test_the_invariants_catch_a_reservation_whose_owner_is_over(rig: Rig) -> None:
    mission = FakeMission("m-0")
    rig.left.positions[0].reserve(mission)
    mission.state = "revoked"
    with pytest.raises(AssertionError):
        create_pallet(rig.right.positions[0], A)  # the next event finds the orphaned reservation


def test_live_pallets_after_a_removal(rig: Rig) -> None:
    first = create_pallet(rig.left.positions[0], A)
    second = create_pallet(rig.left.positions[1], A)
    remove_pallet(first)
    assert live_pallets(rig.env) == (second,)
    assert first.holder is None and rig.left.positions[0].state is PositionState.FREE
    third = create_pallet(rig.left.positions[0], A)
    assert third.id == "pallet-2" and live_pallets(rig.env) == (second, third)
    removed = rig.replay.of(PalletRemoved)
    assert [(e.pallet, e.holder, e.position) for e in removed] == [("pallet-0", "L", "L/0")]


def test_a_pallet_that_cannot_be_removed_stays(rig: Rig) -> None:
    held = create_pallet(rig.left.positions[0], A)
    mission = FakeMission("m-0")
    rig.left.positions[0].reserve_exit(mission)
    with pytest.raises(ValueError, match="m-0"):
        remove_pallet(held)  # a mission will take it
    rig.left.positions[0].release_exit(mission, "revoked")
    rig.left.positions[0]._take(rig.agv)
    with pytest.raises(ValueError, match="vehicle-0"):
        remove_pallet(held)  # on a vehicle
    rig.right.positions[0].reserve(mission)
    rig.right.positions[0]._place(held)
    remove_pallet(held)
    with pytest.raises(ValueError, match="removed already"):
        remove_pallet(held)
    assert live_pallets(rig.env) == ()


@pytest.mark.parametrize("field", ["duration", "distance"])
@pytest.mark.parametrize("value", [-1.0, math.nan, math.inf, -math.inf])
def test_a_phase_refuses_a_negative_or_non_finite_time_or_distance(field: str, value: float) -> None:
    arguments = {"duration": 1.0, "distance": 0.0, field: value}
    with pytest.raises(ValueError, match=field):
        Phase("lift", **arguments)


def test_a_phase_refuses_a_distance_in_no_time() -> None:
    with pytest.raises(ValueError, match="positive duration"):
        Phase("travel_in", 0.0, 1.0)
    assert Phase("lift", 0.0).distance == 0.0
    phase = Phase("travel_in", 2.0, 1.5, loaded=True)
    assert (phase.name, phase.duration, phase.distance, phase.loaded) == ("travel_in", 2.0, 1.5, True)


@pytest.mark.parametrize("extra", [-0.5, math.nan, math.inf])
def test_a_service_refuses_a_negative_or_non_finite_extra_time(extra: float) -> None:
    with pytest.raises(ValueError, match="extra"):
        Service(extra=extra)


def test_the_defaults_of_a_holder(rig: Rig) -> None:
    holder = Holder()
    position = rig.left.positions[0]
    pallet = create_pallet(position, A)
    assert holder.service(position, pallet, rig.agv, "pick_up") == Service() == Service(0.0, None, None, None)
    assert holder.service_lock(position) is None
    assert holder.approach(position, "drop_off") == ()
    assert holder.lanes() == ()
    assert holder.check_reachable(position, rig.agv, "pick_up") is None
    assert holder.service_time(rig.agv.agv_type, position, "drop_off", load_weight=3.0) == 0.0
    assert holder.service_nodes() == frozenset() and holder.free_positions() == () and holder.pallets() == ()
    assert holder.picked_up(position, pallet) is None and holder.dropped_off(position, pallet) is None
    assert position.state is PositionState.OCCUPIED  # the default hooks changed nothing


def test_a_holder_names_the_service_nodes_of_its_positions(rig: Rig) -> None:
    assert rig.left.service_nodes() == {rig.left.node} and rig.left.node.id == "N1"
    assert rig.right.service_nodes() == {rig.right.node}
    assert rig.left.positions[1].node is rig.left.node


def test_a_pallet_and_a_position_have_a_readable_form(rig: Rig) -> None:
    pallet = create_pallet(rig.left.positions[0], A)
    assert repr(pallet) == "Pallet('pallet-0', sku='A')"
    assert repr(rig.left.positions[0]) == "Position('L/0', occupied)"


def test_an_environment_with_pallets_is_collected_after_close() -> None:
    import gc
    import weakref

    env = Environment()
    where = declare(env, LayoutGraph([Node("N1", 0.0, 0.0)], []))
    store = Buffer(env=env, name="S", node=where.ref("N1"), capacity=1, source=(A,))
    agv = AGV(env=env, agv_type=Rig().agv.agv_type, agv_id="vehicle-0")
    env.activate()
    position = store.positions[0]
    position._take(agv)
    store.picked_up(position, agv.pallet)  # type: ignore[arg-type]  # the refill: a new pallet at the position
    assert len(live_pallets(env)) == 2
    ref = weakref.ref(env)
    env.close()
    del env, where, store, agv, position
    gc.collect()
    assert ref() is None  # the pallet book lives and dies with its environment
