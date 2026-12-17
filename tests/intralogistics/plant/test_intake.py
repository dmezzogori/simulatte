"""The demand intake of the plant: what a generator receives, when an order is issued, and the checks that make a
demand error. Also the small reference plant (``sr01_config()``) built and run to its horizon with slots that decide
nothing, issuing its five orders, with the plant's invariants and their lane checks after every event, and the
invariants' own checks fed violations."""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Sequence
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.events import RunFailed
from simulatte.intralogistics.plant import (
    ConfigError,
    DemandContext,
    DemandError,
    Order,
    OrderIssued,
    Plant,
    PlantTrigger,
    ShippingOrder,
    build_plant,
    check_order,
    plant_environment,
)
from simulatte.intralogistics.plant.config import DemandConfig
from simulatte.intralogistics.plant.validation import Problem
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    FixedDemand,
    IdleSlot,
    LaneCounts,
    PlantInvariants,
    checked_run,
    fixed_demand,
    idle_controller,
    orders_of,
    sr01_config,
)

STEPS = 10_000
"""The cap of SimPy steps of a run of the small reference plant whose slots decide nothing: it takes about 30."""

SR01 = sr01_config()
COMPOSITION = (("S1", 4), ("S2", 2))


class Spy(IdleSlot):
    """A charging slot that listens to ``ORDER_ISSUED`` and records, at each
    round, the time and the subjects raised with it."""

    listens = frozenset({PlantTrigger.ORDER_ISSUED})

    def __init__(self) -> None:
        self.rounds: list[tuple[float, list[Any]]] = []

    def decide(self, view: Any) -> None:
        subjects = [subject for trigger, subject in view.raised() if trigger is PlantTrigger.ORDER_ISSUED]
        self.rounds.append((float(view.now), subjects))


def plant_of(demand: FixedDemand, config: Any = SR01, **slots: Any) -> Plant:
    return build_plant(plant_environment(config), config, controller=idle_controller(**slots), demand=demand)


def issued(plant: Plant) -> list[OrderIssued]:
    found: list[OrderIssued] = []
    plant.env.bus.subscribe(found.append, (OrderIssued,))
    return found


def failures(plant: Plant) -> list[RunFailed]:
    found: list[RunFailed] = []
    plant.env.bus.subscribe(found.append, (RunFailed,))
    return found


# --- the reference plant with idle slots ---------------------------------------------------------------------------


def test_sr01_runs_to_its_horizon_with_idle_slots() -> None:
    """The small reference plant with ``idle_controller()``: five orders issued at 600 ... 3000 s, none at 3600 s, the
    generator asked six times, and the plant's invariants with their lane checks after every event, to the horizon."""
    demand = fixed_demand(orders_of(SR01, *SR01_ROWS))
    spy = Spy()
    plant = plant_of(demand, charging=spy)
    invariants = PlantInvariants(plant)
    assert invariants.lanes
    events, failed = issued(plant), failures(plant)
    steps = checked_run(plant, steps=STEPS)()

    env = plant.env
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert [event.t for event in events] == [600.0, 1200.0, 1800.0, 2400.0, 3000.0]
    assert [event.order for event in events] == [f"order-{n}" for n in range(1, 6)]
    assert [event.sequence for event in events] == [1, 2, 3, 4, 5]
    assert [event.issue for event in events] == [600.0, 1200.0, 1800.0, 2400.0, 3000.0]
    assert [event.appointment for event in events] == [1800.0, 2400.0, 3000.0, 3600.0, 4200.0]
    assert [event.deadline for event in events] == [2400.0, 3000.0, 3600.0, 4200.0, 4800.0]
    assert {event.composition for event in events} == {COMPOSITION}
    assert "deviation" not in OrderIssued.payload_fields  # a realisation is not shown before its event
    assert [generator.asks for generator in demand.generators] == [6]  # the sixth order, at 3600 s, is dropped

    orders = plant.orders()
    assert [order.id for order in orders] == [f"order-{n}" for n in range(1, 6)]
    assert [order.release for order in orders] == [600.0, 1200.0, 1800.0, 2400.0, 3000.0]  # appointment - k
    # a truck arrives at its order's actual arrival when it is before the horizon
    assert [order.actual_arrival for order in orders] == [1800.0, 2400.0, 3000.0, None, None]
    assert all(not hasattr(order, "deviation") for order in orders)
    assert {tuple((sku.id, q) for sku, q in order.composition) for order in orders} == {COMPOSITION}
    assert {order.quantity for order in orders} == {6}
    assert [(t, [subject.id for subject in subjects]) for t, subjects in spy.rounds] == [
        (600.0 * n, [f"order-{n}"]) for n in range(1, 6)
    ]
    assert all(isinstance(subjects[0], ShippingOrder) for _, subjects in spy.rounds)
    assert invariants.checked > 0 and invariants.pallets.checked > 0
    assert steps < STEPS


def test_the_context_a_generator_receives() -> None:
    """A generator's context: the SKU list, Q, the demand parameters and k, and the generator's own streams; nothing of
    the state."""
    demand = fixed_demand([])
    plant = plant_of(demand)
    assert demand.contexts == []  # the factory is called at activation
    checked_run(plant, steps=STEPS)()
    (context,) = demand.contexts
    assert isinstance(context, DemandContext)
    assert (context.skus, context.Q, context.k) == (("S1", "S2"), 6, 1200.0)
    assert isinstance(context.config, DemandConfig) and context.config == SR01.with_defaults().demand
    assert context.stream("interarrival") is plant.env.rng("demand.interarrival")
    assert "_env" not in repr(context)
    assert [field.name for field in dataclasses.fields(context) if not field.name.startswith("_")] == [
        "skus",
        "Q",
        "config",
        "k",
    ]


def test_the_order_record() -> None:
    order = Order(sequence=3, issue=10.0, composition=COMPOSITION, appointment=1300.0, deviation=-5.0, deadline=1900.0)
    assert (order.id, order.quantity, order.actual_arrival, order.profile) == ("order-3", 6, 1295.0, None)


def test_an_order_at_or_after_the_horizon_is_dropped_unchecked() -> None:
    """An order whose issue is at or after the end of the run is not issued, not checked, and ends the intake."""
    for issue in (3600.0, 5000.0):
        bad = Order(sequence=7, issue=issue, composition=(("S9", 0),), appointment=0.0, deviation=0.0, deadline=0.0)
        demand = fixed_demand([bad, *orders_of(SR01, (600.0, COMPOSITION))])
        plant = plant_of(demand)
        events = issued(plant)
        checked_run(plant, steps=STEPS)()
        assert events == [] and demand.generators[0].asks == 1 and plant.env.now == 3600.0


@pytest.mark.parametrize(
    "issues",
    [
        (0.1 + 0.2, (0.1 + 0.2) * 7),
        (0.2, 0.7002),  # from 0.2, a step of 0.7002 - 0.2 falls short of 0.7002
        (0.7000000000000001, 1.7007),  # from 0.7000000000000001, a step of the difference overshoots 1.7007
    ],
)
def test_an_order_is_issued_at_its_exact_time(issues: tuple[float, float]) -> None:
    # compared exactly, not within 1e-9: the intake promises the issue time itself, to the last bit
    demand = fixed_demand(orders_of(SR01, *((issue, COMPOSITION) for issue in issues)))
    plant = plant_of(demand)
    events = issued(plant)
    checked_run(plant, steps=STEPS)()
    assert [event.t for event in events] == list(issues)


# --- demand errors ------------------------------------------------------------------------------------------------


def first(**changes: Any) -> list[Order]:
    """The small reference plant's first two orders, the first changed by `changes`."""
    orders = orders_of(SR01, *SR01_ROWS[:2])
    return [dataclasses.replace(orders[0], **changes), orders[1]]


def second(**changes: Any) -> list[Order]:
    """The small reference plant's first two orders, the second changed by `changes`."""
    orders = orders_of(SR01, *SR01_ROWS[:2])
    return [orders[0], dataclasses.replace(orders[1], **changes)]


VIOLATIONS = {
    "duplicate SKU": (first(composition=(("S1", 3), ("S1", 3))), 1, "SKUs are distinct", 600.0),
    "unknown SKU": (first(composition=(("S9", 6),)), 1, "SKUs are known", 600.0),
    "quantity 0": (first(composition=(("S1", 0), ("S2", 6))), 1, "quantities are positive integers", 600.0),
    "total 34": (first(composition=(("S1", 34),)), 1, "1 <= q <= 33", 600.0),
    "issue_1 = 0": (first(issue=0.0), 1, "issue_1 > 0", 0.0),
    "issue not after the previous": (second(issue=600.0), 2, "each issue is later than the previous one", 600.0),
    "appointment < issue + k": (first(appointment=1799.0, deadline=2399.0), 1, "appointment >= issue + k", 600.0),
    "actual_arrival < issue": (first(deviation=-1201.0), 1, "actual_arrival >= issue", 600.0),
    "deadline < appointment": (first(deadline=1799.0), 1, "deadline >= appointment", 600.0),
    "sequence": (second(sequence=3), 2, "the sequence numbers are 1, 2, 3, ...", 1200.0),
    "issue not a number": (first(issue=float("nan")), 1, "the times are finite numbers", 0.0),
    "sequence not an int": (first(sequence=1.0), 1, "the sequence numbers are 1, 2, 3, ...", 600.0),
}


@pytest.mark.parametrize("case", list(VIOLATIONS))
def test_a_demand_violation_raises_a_demand_error(case: str) -> None:
    orders, index, constraint, when = VIOLATIONS[case]
    order = orders[index - 1]
    plant = plant_of(fixed_demand(orders, name="script"))
    failed = failures(plant)
    run = checked_run(plant, steps=STEPS)
    with pytest.raises(DemandError) as caught:
        run()
    error = caught.value
    assert (error.generator, error.order) == ("script", order.sequence)
    assert error.output == repr(order)
    assert error.constraint.startswith(constraint), error.constraint
    assert "script" in str(error) and f"order {order.sequence}" in str(error) and constraint in str(error)
    assert plant.env.now == when
    assert failed == [] and plant.env.failure is None  # a demand error is not a RunFailure
    assert [issued.sequence for issued in plant.orders()] == list(range(1, index))


def test_a_declared_quantity_is_checked_at_the_issue() -> None:
    """A generator that declares its orders' size is held to it; without the declaration the order stands."""
    orders = orders_of(SR01, (600.0, (("S1", 3), ("S2", 2))))
    plant = plant_of(fixed_demand(orders, quantity=6))
    run = checked_run(plant, steps=STEPS)
    with pytest.raises(DemandError) as caught:
        run()
    assert caught.value.constraint.startswith("q = Q") and plant.env.now == 600.0
    plant = plant_of(fixed_demand(orders))
    events = issued(plant)
    checked_run(plant, steps=STEPS)()
    assert [(event.order, event.composition) for event in events] == [("order-1", (("S1", 3), ("S2", 2)))]


def test_an_output_that_is_not_an_order() -> None:
    demand = fixed_demand([])
    demand.orders.append("an order")  # type: ignore[arg-type]
    plant = plant_of(demand)
    with pytest.raises(DemandError) as caught:
        checked_run(plant, steps=STEPS)()
    assert (caught.value.order, caught.value.output) == (None, repr("an order"))
    assert plant.env.now == 0.0


class Odd(Exception):
    """An exception whose constructor does not take its own ``args``: SimPy's copy of it would fail."""

    def __init__(self, first: str, second: str) -> None:
        super().__init__(f"{first} and {second}")


@pytest.mark.parametrize(
    "error",
    [
        ConfigError([Problem("demand.composition", "missing", "a composition", "custom_composer", "error")]),
        Odd("one", "two"),
    ],
    ids=["ConfigError", "odd"],
)
def test_what_a_factory_raises_comes_out_unchanged(error: Exception) -> None:
    """The factory is called at activation outside any process: its exception leaves ``env.run()`` as raised, not as
    SimPy's copy (a ``ConfigError``'s message split into characters, a ``TypeError`` for a constructor that does not
    take its ``args``)."""

    def factory(context: DemandContext) -> Any:
        raise error

    plant = build_plant(plant_environment(SR01), SR01, controller=idle_controller(), demand=factory)
    with pytest.raises(type(error)) as caught:
        checked_run(plant, steps=STEPS)()
    assert caught.value is error and str(caught.value) == str(error)


def test_a_demand_error_survives_simpy_copying_it() -> None:
    """SimPy re-raises a failed process's exception as ``type(exc)(*exc.args)``: the fields survive."""
    error = DemandError("g", 4, "Order(...)", "deadline >= appointment")
    copy = type(error)(*error.args)
    assert (copy.generator, copy.order, copy.output, copy.constraint) == (
        "g",
        4,
        "Order(...)",
        "deadline >= appointment",
    )
    assert str(copy) == str(error) and isinstance(copy, ValueError)


def drawn_issues(sequences: int = 1000, horizon: float = 3600.0) -> list[float]:
    """The issue times of `sequences` seeded one-hour runs of a Poisson process of mean interarrival 600 s, summed in
    floats as a generator does."""
    issues = []
    for seed in range(sequences):
        rng = random.Random(seed)
        issue = rng.expovariate(1 / 600)
        while issue < horizon:
            issues.append(issue)
            issue += rng.expovariate(1 / 600)
    return issues


def test_the_intake_accepts_every_appointment_computed_with_the_lead_equal_to_k() -> None:
    """The small reference plant's lead time is its constant 1200 s and its ``k`` is 1200 s, so ``appointment = issue
    + L`` is ``issue + k`` in floats, and the intake, which tests ``appointment >= issue + k``, accepts it for every
    drawn issue; the difference ``appointment - issue >= k`` in floats would refuse about a tenth of them."""
    k, skus = 1200.0, ("S1", "S2")
    issues = drawn_issues()
    short = [issue for issue in issues if (issue + k) - issue < k]
    assert len(short) > 100, "the draw must hold issues whose float difference falls short of k"
    for issue in issues:
        appointment = issue + k
        order = Order(1, issue, COMPOSITION, appointment, 0.0, appointment + 600.0)
        assert check_order(order, previous=None, skus=skus, k=k, Q=6) is None, order


def test_the_intake_accepts_a_deviation_equal_to_minus_the_lead() -> None:
    """With a deviation of minus the lead (``L_min + deviation_min = 0``) the actual arrival is
    the issue; ``fl(fl(issue + L) - L)`` falls below the issue for some issue times, and the intake accepts it."""
    lead, skus = 1200.0, ("S1", "S2")
    below = [issue for issue in drawn_issues() if (issue + lead) - lead < issue]
    assert len(below) > 100, "the draw must hold issues whose arrival, computed in floats, falls below the issue"
    for issue in below:
        appointment = issue + lead
        order = Order(1, issue, COMPOSITION, appointment, -lead, appointment + 600.0)
        assert order.actual_arrival < order.issue
        assert check_order(order, previous=None, skus=skus, k=lead, Q=6) is None, order


def test_the_boundary_of_the_check_of_an_order_s_times() -> None:
    """An appointment at exactly ``issue + k`` is accepted, the float below it is refused with both sides
    printed; likewise an actual arrival at ``issue`` and the float below ``issue - deviation``."""
    skus, k, issue = ("S1", "S2"), 1200.0, 848.0320216211587
    exact_ = issue + k
    just = math.nextafter(exact_, 0.0)
    assert just < exact_
    ok = Order(1, issue, COMPOSITION, exact_, 0.0, exact_ + 600.0)
    assert check_order(ok, previous=None, skus=skus, k=k, Q=6) is None
    short = check_order(dataclasses.replace(ok, appointment=just), previous=None, skus=skus, k=k, Q=6)
    assert short is not None and short.startswith("appointment >= issue + k")
    assert repr(just) in short and repr(exact_) in short
    early = dataclasses.replace(ok, deviation=-k)
    assert check_order(early, previous=None, skus=skus, k=k, Q=6) is None
    earlier = check_order(dataclasses.replace(early, deviation=-(k + 1.0)), previous=None, skus=skus, k=k, Q=6)
    assert earlier is not None and earlier.startswith("actual_arrival >= issue")
    # the second constraint alone: k = 600 leaves the first satisfied, and the float below issue - deviation is refused
    lead = 1200.0
    below = dataclasses.replace(ok, appointment=math.nextafter(issue + lead, 0.0), deviation=-lead)
    assert below.appointment >= issue + 600.0
    refused = check_order(below, previous=None, skus=skus, k=600.0, Q=6)
    assert refused is not None and refused.startswith("actual_arrival >= issue")
    assert (
        check_order(dataclasses.replace(below, appointment=issue + lead), previous=None, skus=skus, k=600.0, Q=6)
        is None
    )


def test_check_order() -> None:
    orders = orders_of(SR01, *SR01_ROWS[:2])
    skus = ("S1", "S2")
    assert check_order(orders[0], previous=None, skus=skus, k=1200.0, Q=None) is None
    assert check_order(orders[1], previous=orders[0], skus=skus, k=1200.0, Q=6) is None
    late = check_order(orders[1], previous=orders[0], skus=skus, k=1201.0, Q=None)
    assert late is not None and late.startswith("appointment >= issue + k")
    assert check_order(orders[1], previous=None, skus=skus, k=0.0, Q=None) is not None  # sequence 2 first
    early = check_order(dataclasses.replace(orders[0], issue=0.0), previous=None, skus=skus, k=0.0, Q=None)
    assert early is not None and early.startswith("issue_1 > 0")
    bad = dataclasses.replace(orders[0], composition=[("S1", 6)])  # type: ignore[arg-type]
    assert check_order(bad, previous=None, skus=skus, k=0.0, Q=None).startswith("the composition is")  # type: ignore[union-attr]
    assert check_order(
        dataclasses.replace(orders[0], composition=(("S1", True),)), previous=None, skus=skus, k=0.0, Q=None
    ).startswith("quantities are positive integers")  # type: ignore[union-attr]
    nan = dataclasses.replace(orders[0], deadline=float("nan"))
    assert check_order(nan, previous=None, skus=skus, k=0.0, Q=None).startswith("the times are finite")  # type: ignore[union-attr]


# --- a factory's check of the configuration ----------------------------------------------------------------------


def test_a_factory_whose_check_raises_builds_nothing() -> None:
    seen: list[Any] = []

    def refuse(config: Any) -> None:
        seen.append(config)
        raise ConfigError([Problem("demand.composition", "missing", "a composition", "custom_composer", "error")])

    demand = fixed_demand([])
    demand.check = refuse  # type: ignore[attr-defined]
    env = plant_environment(SR01)
    with pytest.raises(ConfigError):
        build_plant(env, SR01, controller=idle_controller(), demand=demand)
    assert seen == [SR01]
    assert env.entities.live() == () and not any("network" in patch for _, patch in env.layout._coordinator._code)
    demand.check = seen.append  # type: ignore[attr-defined]
    build_plant(env, SR01, controller=idle_controller(), demand=demand)
    assert seen == [SR01, SR01]


def test_a_demand_error_out_of_a_debug_environment() -> None:
    """The same error in a debug environment, where events are validated against the catalog."""
    env = Environment(seed=9950000, debug=True)
    plant = build_plant(env, SR01, controller=idle_controller(), demand=fixed_demand(second(deadline=0.0)))
    events = issued(plant)
    with pytest.raises(DemandError, match="deadline >= appointment"):
        checked_run(plant, steps=STEPS)()
    assert [event.order for event in events] == ["order-1"]


# --- the plant's invariants ----------------------------------------------------------------------------------------


def test_the_plant_invariants_hold_through_lane_traffic() -> None:
    """The small reference plant with its slots idle but for ``NearestParking``, and missions given through the fleets:
    B-1 drops a pallet at row 1, column 11 of ``area-0.0`` and parks; C-1 then loads it into a truck while A-1 drops
    another at column 10. C-1 waits for the row on ``C:0``, the node before its junction, while B-1 leaves the row; the
    truck departs with its pallet. The invariants and their lane checks hold after every event, and ``LaneCounts``
    counts that wait as the one wait for a row."""
    from simulatte.intralogistics.dock import Truck
    from simulatte.intralogistics.pallet import create_pallet
    from simulatte.intralogistics.policies import NearestParking

    from simulatte.intralogistics.fleet import MissionRules

    plant = plant_of(fixed_demand([]), rest=NearestParking())
    for fleet in plant.fleets.values():  # the missions scripted here test the invariants, not the plant's rules
        fleet.rules = MissionRules()
    env = plant.env
    rack, area = plant.racks[0], plant.areas[0]
    s1 = plant.coordinator.skus["S1"]
    first_pallet = create_pallet(rack.slot(0, 0, "left", 0), s1)
    second_pallet = create_pallet(rack.slot(1, 2, "right", 1), s1)
    invariants = PlantInvariants(plant)
    counts = LaneCounts.of(plant)
    a, b, c = (plant.fleets[f].vehicles[0] for f in "ABC")
    waits: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = []

    def on_wait(event: Any) -> None:
        node = plant.fleets["C"].vehicles[0].current_node if event.agv == "C-1" else None
        waits.append((event.agv, "" if node is None else node.id, tuple(event.resources), tuple(event.blockers)))

    from simulatte.intralogistics.events import TrafficWaitStarted

    env.bus.subscribe(on_wait, (TrafficWaitStarted,))
    done: list[float] = []

    def script() -> Any:
        dropped = plant.fleets["B"].assign(first_pallet, area.position(0, 10), b)
        while dropped.concluded_at is None:
            yield env.timeout(1)
        truck = Truck(env=env, dock=plant.docks[0], capacity=33)
        stored = plant.fleets["A"].assign(second_pallet, area.position(0, 9), a)
        loaded = plant.fleets["C"].assign(first_pallet, truck.positions[0], c)
        while stored.concluded_at is None or loaded.concluded_at is None:
            yield env.timeout(1)
        truck.depart()
        done.append(float(env.now))

    run = checked_run(plant, steps=STEPS, until=600.0)
    env.process(script())
    run()
    assert done and env.now == 600.0 and env.failure is None
    assert ("C-1", "C:0", ("lane:SA0.0:1", "C:0~C:1", "C:1"), ("B-1",)) in waits
    # ``LaneCounts`` finds that wait for a row, B-1 holding its zone
    assert (counts.waits, counts.row_waits) == (len(waits), 1)
    assert [(agv.id, agv.current_node.id) for agv in (a, b, c)] == [("A-1", "PA"), ("B-1", "PB"), ("C-1", "PC")]
    assert invariants.departed == {"S1": 1} and invariants.created == {"S1": 2}
    assert area.position(0, 9).pallet is second_pallet
    assert invariants.checked > 500


def invariants_of(**pallets: Any) -> tuple[Plant, PlantInvariants]:
    """The small reference plant, activated, with the invariants attached; `pallets` maps a staging position (row,
    column) of ``area-0.0`` to a SKU id to create there before activation."""
    from simulatte.intralogistics.pallet import create_pallet

    plant = plant_of(fixed_demand([]))
    for where, sku in pallets.items():
        row, column = (int(part) for part in where.split("_")[1:])
        create_pallet(plant.areas[0].position(row, column), plant.coordinator.skus[sku])
    invariants = PlantInvariants(plant)
    plant.env.activate()
    return plant, invariants


def move(invariants: PlantInvariants, agv: str, path: Sequence[str]) -> None:
    """Feed `invariants` the moves of `agv` along `path`, as the travel executor reports them."""
    from simulatte._wire import FrozenMap
    from simulatte.intralogistics.events import AgvMoveEnded, AgvMoveStarted

    for source, target in zip(path, path[1:]):
        invariants(
            AgvMoveStarted(agv=agv, from_node=source, to_node=target, t_end=1.0, motion=FrozenMap({}), loaded=False)
        )
        invariants(AgvMoveEnded(agv=agv, node=target, battery=None))


def wait(invariants: PlantInvariants, agv: str, node: str, resources: tuple[str, ...]) -> None:
    from simulatte.intralogistics.events import TrafficWaitStarted

    invariants(TrafficWaitStarted(agv=agv, node=node, resources=resources, blockers=("A-1",), reason="occupied"))


ROW_1 = ("SA0.0:1.in", *(f"SA0.0:1.{column}" for column in range(1, 12)), "SA0.0:1.out")


def test_the_lane_checks_find_what_they_look_for() -> None:
    """Each lane check raises on a violation fed to a fresh set of invariants; the legitimate cases pass."""
    _, invariants = invariants_of()
    move(invariants, "B-1", ("B:1", "SA0.0:1.in"))
    with pytest.raises(AssertionError, match="two vehicles on a row"):
        move(invariants, "C-1", ("C:1", "SA0.0:1.out"))

    _, invariants = invariants_of()
    move(invariants, "B-1", ("B:2", "B:1"))
    wait(invariants, "B-1", "SA0.0:1.in", ("B:1~SA0.0:1.in", "SA0.0:1.in"))  # for the connector alone: allowed
    with pytest.raises(AssertionError, match="on its access node or junction"):
        wait(invariants, "B-1", "SA0.0:1.in", ("lane:SA0.0:1", "B:1~SA0.0:1.in"))
    _, invariants = invariants_of()
    move(invariants, "B-1", ("B:3", "B:2"))
    wait(invariants, "B-1", "B:1", ("lane:SA0.0:1", "B:2~B:1"))  # on the node before the junction

    _, invariants = invariants_of()
    move(invariants, "B-1", ("B:1", *ROW_1))
    with pytest.raises(AssertionError, match="left a row by the other access node"):
        move(invariants, "B-1", ("SA0.0:1.out", "C:1"))
    _, invariants = invariants_of()
    move(invariants, "B-1", ("B:1", *ROW_1[:4], *reversed(ROW_1[:3]), "B:1"))  # in and out on the left

    _, invariants = invariants_of(at_0_0="S1")
    with pytest.raises(AssertionError, match="entered a position holding a pallet"):
        move(invariants, "C-1", ("C:1", "SA0.0:1.in", "SA0.0:1.1"))


def test_conservation_finds_a_pallet_that_left_the_plant() -> None:
    from simulatte.intralogistics.pallet import create_pallet, remove_pallet

    plant = plant_of(fixed_demand([]))
    pallet = create_pallet(plant.stands[0].position, plant.coordinator.skus["S2"])
    PlantInvariants(plant)
    plant.env.activate()
    with pytest.raises(AssertionError, match="conservation"):
        remove_pallet(pallet)


def test_the_state_durations_find_a_change_from_another_state() -> None:
    from simulatte.intralogistics.events import AgvStateChanged

    _, invariants = invariants_of()
    invariants(AgvStateChanged(agv="A-1", state="IDLE", previous="IDLE"))  # from the state it is in: accepted
    with pytest.raises(AssertionError, match="state durations: the previous state differs"):
        invariants(AgvStateChanged(agv="A-1", state="SERVICE", previous="LOADED_TRAVEL"))
