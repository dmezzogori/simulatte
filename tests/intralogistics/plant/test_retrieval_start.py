"""``AssignAtRetrievalStart``, the reference area-assignment policy that holds stock in the rack (companion §15, W96).

The rule, as worded in §15::

    start(o)  = max(o.release, o.appointment - (T_B(o.quantity) + margin))
    T_B(q)    = rounds(q) x t_B
    rounds(q) = sum over the columns j = 1 .. ceil(q / 3) of ceil(min(3, q - 3 (j - 1)) / N_B)
    t_B       = d_empty / v_unloaded_B + d_load / v_loaded_B + t_pickup_base_B
                + h_max / v_lift_unloaded_B + h_max / v_descent_loaded_B + t_dropoff_base_B

with ``d_load`` the longest loaded ``view.distance`` from a rack slot to a staging position, ``d_empty`` the longest
unloaded one back (a pair without a route left out) and ``h_max`` the highest ``view.level_height`` of a slot. The rule
is checked on a view made by hand (:class:`HandView`, every value written in the test) and in SR-01, whose values the
companion derives by hand.
"""

from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from simulatte.intralogistics.control import Wait
from simulatte.intralogistics.events import DecisionApplied
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    REFERENCE_POLICIES,
    AssignArea,
    AssignAtRelease,
    AssignAtRetrievalStart,
    DemandConfig,
    DemandSummary,
    Dist,
    DockConfig,
    FixedComposer,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    PlantView,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    forbidden_reads,
    plant_environment,
    policy,
    prepare_demand,
    size,
)
from simulatte.intralogistics.plant import reference as reference_module
from tests.intralogistics.plant.named import named_controller
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
    sr04_config,
)

STEPS = 200_000


# --- A view made by hand ---------------------------------------------------------------------------------------------


def place(name: str) -> SimpleNamespace:
    return SimpleNamespace(id=name)


S1, S2, P1, P2 = place("s1"), place("s2"), place("p1"), place("p2")
LOADED = {("s1", "p1"): 10.0, ("s1", "p2"): 12.0, ("s2", "p1"): math.inf, ("s2", "p2"): 20.0}
UNLOADED = {("p1", "s1"): 8.0, ("p2", "s1"): 9.0, ("p1", "s2"): 15.0, ("p2", "s2"): math.inf}
HEIGHTS = {"s1": 0.0, "s2": 2.0}
FLEET_B = SimpleNamespace(
    v_unloaded=Decimal(2),
    v_loaded=Decimal(1),
    t_pickup_base=Decimal(3),
    v_lift_unloaded=Decimal("0.5"),
    v_descent_loaded=Decimal("0.25"),
    t_dropoff_base=Decimal(5),
)
T_B = 15.0 / 2.0 + 20.0 / 1.0 + 3.0 + 2.0 / 0.5 + 2.0 / 0.25 + 5.0
"""``t_B`` of :class:`HandView` by hand: ``d_empty`` 15 (p1 to s2; p2 to s2 has no route), ``d_load`` 20 (s2 to p2;
s2 to p1 has no route), ``h_max`` 2: 7.5 + 20 + 3 + 4 + 8 + 5 = 47.5 s."""


def order(sequence: int, appointment: float, release: float, quantity: int = 6) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"order-{sequence}", sequence=sequence, appointment=appointment, release=release, quantity=quantity
    )


class HandView:
    """The reads ``AssignAtRetrievalStart`` makes, answered from the tables above: one rack of slots s1 and s2, one area
    of positions p1 and p2, fleet B's parameters as ``Decimal``s and ``N_B`` 2. It counts the distances asked."""

    def __init__(
        self,
        now: float,
        eligible: tuple[Any, ...],
        *,
        free: tuple[Any, ...] = ("area-a",),
        n_b: int = 2,
        orders: tuple[Any, ...] = (),
        docks: dict[str, str] | None = None,
    ):
        self.now = now
        self._eligible = eligible
        self._free = free
        self._orders = orders
        self._docks = docks or {}
        self.config = SimpleNamespace(fleets=SimpleNamespace(N_B=n_b, B=FLEET_B))
        self.asked = 0

    def eligible(self) -> tuple[Any, ...]:
        return self._eligible

    def free_areas(self) -> tuple[Any, ...]:
        return self._free

    def orders(self) -> tuple[Any, ...]:
        return self._orders

    def dock_of(self, area: Any) -> str:
        return self._docks.get(area, "dock-0")

    def racks(self) -> tuple[Any, ...]:
        return (SimpleNamespace(positions=(S1, S2)),)

    def areas(self) -> tuple[Any, ...]:
        return (SimpleNamespace(positions=(P1, P2)),)

    def distance(self, origin: Any, destination: Any, *, loaded: bool = False) -> float:
        self.asked += 1
        return (LOADED if loaded else UNLOADED)[origin.id, destination.id]

    def level_height(self, position: Any) -> float:
        return HEIGHTS[position.id]


def decide(policy_: AssignAtRetrievalStart, view: HandView) -> Any:
    return policy_.decide(view)  # ty: ignore[invalid-argument-type]


def assigned(answer: Any) -> tuple[Any, Any]:
    """The order and area of an ``AssignArea`` answer (its equality is identity)."""
    assert isinstance(answer, AssignArea)
    return answer.order, answer.area


@pytest.mark.parametrize(
    ("quantity", "rounds"),
    [(1, 1), (2, 1), (3, 2), (4, 3), (6, 4), (7, 5), (33, 22)],
)
def test_the_start_counts_rounds_of_b_missions_column_by_column(quantity: int, rounds: int) -> None:
    """``rounds(q)`` with ``N_B`` 2, by hand: a column of three rows takes ceil(3 / 2) = 2 rounds, its last column
    ceil(r / 2) for its r rows (q 4: 2 + 1; q 7: 2 + 2 + 1; q 33: eleven columns of 2). The order (appointment 2000,
    release 0) is assignable from ``2000 - rounds x 47.5``: at that instant, not one ulp before."""
    start = 2000.0 - (rounds * T_B + 0.0)
    first = order(1, 2000.0, 0.0, quantity)
    rule = AssignAtRetrievalStart(margin_factor=0)
    before = decide(rule, HandView(math.nextafter(start, -math.inf), (first,)))
    assert before == Wait(until=start)
    assert assigned(decide(rule, HandView(start, (first,)))) == (first, "area-a")


def test_the_terms_are_the_longest_routes_and_the_top_level_and_are_kept() -> None:
    """``t_B`` = 47.5 s (:data:`T_B`); with ``N_B`` 1 an order of 6 takes 6 rounds, 285 s. The distances are asked once,
    at the first question, and kept for the view: a second question asks none; another view is a plant of its own and
    is asked again (its ``N_B`` read again too)."""
    rule = AssignAtRetrievalStart(margin_factor=0)
    first = order(1, 1000.0, 0.0)
    view = HandView(0.0, (first,), n_b=1)
    assert decide(rule, view) == Wait(until=1000.0 - (6 * T_B + 0.0))
    asked = view.asked
    assert asked == 2 * len(LOADED)
    view.now = 900.0
    assert assigned(decide(rule, view)) == (first, "area-a")
    assert view.asked == asked
    other = HandView(0.0, (first,), n_b=2)
    assert decide(rule, other) == Wait(until=1000.0 - (4 * T_B + 0.0))
    assert other.asked == asked


def test_the_margin_moves_the_start_earlier() -> None:
    """``margin`` 100: order (appointment 1000, release 0, q 6, ``N_B`` 2) starts at 1000 - (190 + 100) = 710."""
    first = order(1, 1000.0, 0.0)
    assert decide(AssignAtRetrievalStart(margin_factor=0, margin=100), HandView(0.0, (first,))) == Wait(
        until=1000.0 - (4 * T_B + 100.0)
    )
    assert decide(AssignAtRetrievalStart(margin_factor=0, margin=Decimal("100")), HandView(0.0, (first,))) == Wait(
        until=710.0
    )
    assert decide(AssignAtRetrievalStart(margin_factor=0, margin=Fraction(200, 2)), HandView(0.0, (first,))) == Wait(
        until=710.0
    )


def test_the_margin_factor_scales_the_window() -> None:
    """W103: the margin is ``margin_factor x T_B(q)``, evaluated with the window as written,
    ``(T_B(q) + margin_factor x T_B(q)) + margin``. ``N_B`` 2, appointment 1000, release 0: q 6 (4 rounds, 190 s) with
    factor 0.5 starts at 1000 - (190 + 95) = 715, and 705 with ``margin`` 10 more; q 3 (2 rounds, 95 s) at
    1000 - (95 + 47.5) = 857.5; a ``Decimal`` or ``Fraction`` factor is the same float. Factor 0 is W96's start."""
    six, three = order(1, 1000.0, 0.0), order(2, 1000.0, 0.0, 3)
    for factor in (0.5, Decimal("0.5"), Fraction(1, 2)):
        rule = AssignAtRetrievalStart(margin_factor=factor)
        assert rule.margin_factor == 0.5 and rule.margin == 0.0
        assert (
            decide(rule, HandView(0.0, (six,)))
            == Wait(until=1000.0 - (4 * T_B + 0.5 * (4 * T_B) + 0.0))
            == Wait(until=715.0)
        )
        assert decide(rule, HandView(0.0, (three,))) == Wait(until=857.5)
    both = AssignAtRetrievalStart(margin_factor=0.5, margin=10)
    assert decide(both, HandView(0.0, (six,))) == Wait(until=705.0)
    assert decide(AssignAtRetrievalStart(margin_factor=0), HandView(0.0, (six,))) == Wait(
        until=1000.0 - (4 * T_B + 0.0)
    )


def test_the_area_is_of_the_dock_with_the_least_committed_work() -> None:
    """W111: of the free areas (by dock, then area), the first whose dock has the fewest orders of ``view.orders()``
    (issued, not departed) assigned to it. Dock 0 holds one order not departed (its truck waiting in the yard, say) and
    has a free area, dock 1 none and has one: the order goes to dock 1, where first-free (``AssignAtRelease``'s choice)
    gives dock 0. Equal counts: the first by (dock, area); an order without a dock (not assigned) counts nowhere."""
    first = order(1, 1000.0, 0.0)
    first.dock = None  # not assigned: it counts nowhere
    docks = {"a0.1": "dock-0", "a1.0": "dock-1", "a1.1": "dock-1"}
    waiting = SimpleNamespace(dock="dock-0")
    view = HandView(900.0, (first,), free=("a0.1", "a1.0", "a1.1"), orders=(waiting, first), docks=docks)
    rule = AssignAtRetrievalStart(margin_factor=0)
    assert assigned(decide(rule, view)) == (first, "a1.0")
    assert AssignAtRelease().decide(view).area == "a0.1"  # ty: ignore[invalid-argument-type, unresolved-attribute]
    tied = HandView(900.0, (first,), free=("a0.1", "a1.0"), orders=(first,), docks=docks)
    assert assigned(decide(rule, tied)) == (first, "a0.1")
    busy = HandView(900.0, (first,), free=("a0.1", "a1.0"), orders=(waiting, waiting, SimpleNamespace(dock="dock-1")))
    busy._docks = docks
    assert assigned(decide(rule, busy)) == (first, "a1.0")


def test_a_start_before_the_release_is_the_release() -> None:
    """The fallback: order (appointment 1000, release 900, q 6) has ``1000 - 190 = 810`` before its release, so its
    start is its release: ``Wait`` until 900 at 0, assigned at 900 (assignable at once from its release, as under
    ``AssignAtRelease``)."""
    first = order(1, 1000.0, 900.0)
    rule = AssignAtRetrievalStart(margin_factor=0)
    assert decide(rule, HandView(0.0, (first,))) == Wait(until=900.0)
    released = AssignAtRelease().decide(HandView(900.0, (first,)))  # ty: ignore[invalid-argument-type]
    assert assigned(decide(rule, HandView(900.0, (first,)))) == assigned(released) == (first, "area-a")


def test_the_order_of_service_and_the_wait() -> None:
    """Orders by (appointment, sequence); the first whose start is not later than now gets the first free area.

    - Order 1 (q 3, appointment 1000: start 1000 - 2 x 47.5 = 905) and order 2 (q 6, appointment 1050: start 1050 - 190
      = 860): at 0 the answer is ``Wait`` until the least start, 860, order 2's, though order 1 is due first; at 860
      order 2, due later, is assigned (the larger order due later goes first); at 905 order 1 is.
    - Two orders past their start at once: the earlier appointment first; equal appointments, the smaller sequence.
    - No free area: None, whatever the orders; no eligible order: None."""
    small, large = order(1, 1000.0, 0.0, 3), order(2, 1050.0, 0.0, 6)
    rule = AssignAtRetrievalStart(margin_factor=0)
    assert decide(rule, HandView(0.0, (large, small))) == Wait(until=860.0)
    assert assigned(decide(rule, HandView(860.0, (small, large)))) == (large, "area-a")
    assert assigned(decide(rule, HandView(905.0, (small,), free=("area-b", "area-c")))) == (small, "area-b")
    assert assigned(decide(rule, HandView(950.0, (large, small)))) == (small, "area-a")
    third, fourth = order(3, 1000.0, 0.0), order(4, 1000.0, 0.0)
    assert assigned(decide(rule, HandView(950.0, (fourth, third)))) == (third, "area-a")
    assert decide(rule, HandView(950.0, (large, small), free=())) is None
    assert decide(rule, HandView(950.0, ())) is None


@pytest.mark.parametrize("parameter", ["margin", "margin_factor"])
@pytest.mark.parametrize("margin", [True, None, "3", 1j])
def test_a_margin_that_is_not_a_real_number_is_a_type_error(parameter: str, margin: Any) -> None:
    with pytest.raises(TypeError, match=f"AssignAtRetrievalStart: {parameter} must be"):
        AssignAtRetrievalStart(**{parameter: margin})


@pytest.mark.parametrize(
    "margin",
    [
        -1,
        -0.5,
        math.inf,
        math.nan,
        Decimal("-1"),
        Decimal("NaN"),
        Decimal("1e400"),
        10**400,
        -(10**400),
        Fraction(10**400),
    ],
)
@pytest.mark.parametrize("parameter", ["margin", "margin_factor"])
def test_a_negative_or_infinite_margin_is_a_value_error(parameter: str, margin: Any) -> None:
    with pytest.raises(ValueError, match=f"AssignAtRetrievalStart: {parameter} must be finite"):
        AssignAtRetrievalStart(**{parameter: margin})


def test_no_route_between_the_rack_and_staging_is_a_value_error() -> None:
    """Every pair without a route leaves ``d_load`` without a value: the question raises ``ValueError`` naming the
    policy."""
    view = HandView(0.0, (order(1, 1000.0, 0.0),))
    view.distance = lambda origin, destination, *, loaded=False: math.inf  # ty: ignore[invalid-assignment]
    with pytest.raises(ValueError, match="AssignAtRetrievalStart: no route"):
        decide(AssignAtRetrievalStart(margin_factor=0), view)


def test_a_configuration_without_n_b_is_a_value_error() -> None:
    """``N_B`` absent (a configuration not sized) leaves the rounds without a value: the question raises ``ValueError``
    naming the policy and ``N_B``, before any distance is asked."""
    view = HandView(0.0, (order(1, 1000.0, 0.0),))
    view.config.fleets.N_B = None
    with pytest.raises(ValueError, match="AssignAtRetrievalStart: the configuration has no N_B"):
        decide(AssignAtRetrievalStart(margin_factor=0), view)
    assert view.asked == 0


def test_the_registry_names_it_and_its_module_reads_only_what_a_policy_may() -> None:
    """The registry's name builds the reference set's factor, 1 (W103), with no margin in seconds."""
    assert REFERENCE_POLICIES["area_assignment"]["AssignAtRetrievalStart"] is AssignAtRetrievalStart
    assert AssignAtRetrievalStart.listens == AREA_ASSIGNMENT_TRIGGERS
    named = policy("area_assignment", "AssignAtRetrievalStart")
    assert isinstance(named, AssignAtRetrievalStart) and (named.margin_factor, named.margin) == (1.0, 0.0)
    assert (AssignAtRetrievalStart().margin_factor, AssignAtRetrievalStart().margin) == (1.0, 0.0)
    built = policy("area_assignment", "AssignAtRetrievalStart", margin=30)
    assert isinstance(built, AssignAtRetrievalStart) and built.margin == 30.0 and built.margin_factor == 1.0
    with pytest.raises(TypeError):  # keyword-only: the first positional was seconds before W103
        AssignAtRetrievalStart(900)  # ty: ignore[too-many-positional-arguments]
    assert forbidden_reads(Path(reference_module.__file__).read_text(encoding="utf-8")) == []


# --- SR-01 ----------------------------------------------------------------------------------------------------------


class Recorded(AssignAtRetrievalStart):
    """``AssignAtRetrievalStart`` that records each answer with its instant."""

    def __init__(self, margin_factor: float = 0, margin: float = 0) -> None:
        super().__init__(margin_factor=margin_factor, margin=margin)
        self.answers: list[tuple[float, AssignArea | Wait | None]] = []

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        answer = super().decide(view)
        self.answers.append((view.now, answer))
        return answer


def sr01_run(policy_: AssignAtRetrievalStart, rows: Any, *, until: float, **config: Any) -> tuple[Any, list[Any]]:
    base = sr01_config()
    for path, value in config.items():
        base = base.replace(path, value)
    env = plant_environment(base)
    plant = build_plant(
        env,
        base,
        controller=test_controller(base, area_assignment=policy_),
        demand=fixed_demand(orders_of(base, *rows)),
    )
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    env.bus.subscribe(applied.append, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=until)()
    assert env.failure is None and invariants.checked > 0
    return plant, [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"]


SR01_T_B = 25.5 / 1.0 + 25.5 / 1.0 + 4.0 + 1.7 / 0.5 + 1.7 / 0.5 + 4.0
"""SR-01's ``t_B`` by hand (companion §15): ``d_load`` = ``d_empty`` = 25.5 m (the aisle's first service node, x = 5.6,
to a position of column 11 in an outer row: 7.8 m along the aisle, 2.4 m along backbone B, 15.3 m into the row),
``h_max`` 1.7 m, fleet B at 1 m/s, lifts at 0.5 m/s and base times of 4 s: 65.8 s."""


def test_sr01_order_1_gets_its_area_when_its_retrieval_must_start() -> None:
    """SR-01 (``q`` 6, ``N_B`` 1, ``k`` 1200): ``rounds(6)`` = 6, ``T_B`` = 394.8 s; order 1 (issued and released at
    600, appointment 1800) starts at 1800 - 394.8 = 1405.2 s, against 600 s under ``AssignAtRelease``. At 600 the policy
    answers ``Wait`` until that instant and assigns the order then, to ``area-0.0``; order 2 (appointment 2400) starts
    at 2005.2 s."""
    start_1 = max(600.0, 1800.0 - (6 * SR01_T_B + 0.0))
    start_2 = max(1200.0, 2400.0 - (6 * SR01_T_B + 0.0))
    assert start_1 == pytest.approx(1405.2, abs=1e-9) and start_2 == pytest.approx(2005.2, abs=1e-9)
    rule = Recorded()
    plant, areas = sr01_run(rule, SR01_ROWS[:2], until=2100.0)
    assert areas == [(start_1, ("order-1", "area-0.0")), (start_2, ("order-2", "area-0.1"))]
    waits = [(t, answer.until) for t, answer in rule.answers if isinstance(answer, Wait)]
    assert waits[0] == (600.0, start_1)
    assert all(until in (start_1, start_2) for _, until in waits)
    # the pallets of order 1 are produced and stored from 600 on and wait in the rack until 1405.2
    assert plant.orders()[0].assigned_at == start_1


def test_sr01_the_reference_factor_starts_a_window_of_twice_t_b_earlier() -> None:
    """The reference set's factor 1 (W103), term by term: ``t_B`` = 25.5 / 1 + 25.5 / 1 + 4 + 1.7 / 0.5 + 1.7 / 0.5 + 4
    = 65.8 s; ``rounds(6)`` = 6 (``N_B`` 1); ``T_B(6)`` = 394.8 s; the margin 1 x 394.8 s; order 1 (appointment 1800,
    release 600) starts at 1800 - (394.8 + 394.8 + 0) = 1010.4 s, order 2 (appointment 2400, release 1200) at 1610.4 s.
    The registry's name builds it; SR-01 has one dock, so the area is the first free one."""
    t_b_6 = 6 * SR01_T_B
    start_1 = max(600.0, 1800.0 - (t_b_6 + 1.0 * t_b_6 + 0.0))
    start_2 = max(1200.0, 2400.0 - (t_b_6 + 1.0 * t_b_6 + 0.0))
    assert start_1 == pytest.approx(1010.4, abs=1e-9) and start_2 == pytest.approx(1610.4, abs=1e-9)
    named = policy("area_assignment", "AssignAtRetrievalStart")
    assert isinstance(named, AssignAtRetrievalStart)
    _, areas = sr01_run(named, SR01_ROWS[:2], until=1700.0)
    assert areas == [(start_1, ("order-1", "area-0.0")), (start_2, ("order-2", "area-0.1"))]


def test_sr01_a_margin_past_the_release_assigns_at_once() -> None:
    """``margin`` 900: 1800 - (394.8 + 900) = 505.2 is before order 1's release at 600, so the start is the release:
    order 1 is assigned at its issue, 600 s, with no ``Wait``, as under ``AssignAtRelease``."""
    rule = Recorded(margin=900)
    _, areas = sr01_run(rule, SR01_ROWS[:1], until=700.0)
    assert areas == [(600.0, ("order-1", "area-0.0"))]
    assert not [answer for _, answer in rule.answers if isinstance(answer, Wait)]


def test_sr01_a_short_production_lead_waits_for_the_release() -> None:
    """``k`` 300 (shorter than ``T_B`` 394.8): order 1 (issued 600, appointment 1800) is released at 1500, after
    1800 - 394.8; the policy waits until the release and assigns then."""
    rule = Recorded()
    _, areas = sr01_run(rule, SR01_ROWS[:1], until=1600.0, **{"production.k": 300})
    assert areas == [(1500.0, ("order-1", "area-0.0"))]
    assert [(t, answer.until) for t, answer in rule.answers if isinstance(answer, Wait)][0] == (600.0, 1500.0)


def test_one_instance_serves_two_plants() -> None:
    """The kept values are the view's: one instance asked in two SR-01 plants decides in each as a fresh one does."""
    rule = Recorded()
    _, first = sr01_run(rule, SR01_ROWS[:1], until=1500.0)
    _, second = sr01_run(rule, SR01_ROWS[:1], until=1500.0)
    assert first == second == [(max(600.0, 1800.0 - (6 * SR01_T_B + 0.0)), ("order-1", "area-0.0"))]


# --- G7's truckload plant -------------------------------------------------------------------------------------------


def g7_config() -> PlantConfig:
    """The plant of G7 of the interactive review, sized for orders of a truckload: 33 pallets over 12 SKUs about every
    15 minutes, due 40 minutes after their issue; the sizer computes the counts and ``k`` (1660 s; 96 rack slots, two
    docks of two areas, ``N_B`` 3). The run is two hours, seed 42."""
    vehicle = dict(
        v_loaded=1, v_unloaded=1, acceleration=0.5, deceleration=0.5, t_pickup_base=4, t_dropoff_base=4,
        vehicle_length=0, min_gap=0,
    )  # fmt: skip
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    config = PlantConfig(
        demand=DemandConfig(
            sku_count=12,
            Q=33,
            composition=Profiles(
                profile_count=4,
                profile_mode="automatic",
                code_shares={"A": 0.2, "B": 0.3, "C": 0.5},
                pallet_shares={"A": 0.5, "B": 0.3, "C": 0.2},
                profiles_per_sku_min=1,
                profiles_per_sku_max=2,
                profile_seed=1,
                concentration_mode="simplified",
            ),
            order_interarrival_time=Dist.exponential(900),
            order_lead_time=Dist.constant(2400),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=1800,
        ),
        production=ProductionConfig(pallet_production_time=20),
        docks=DockConfig(staging_areas_by_dock=2),
        warehouse=WarehouseConfig(warehouse_layout="longitudinal", rack_span_positions=3, n_levels=4, search_radius=1),
        network=NetworkConfig(d_1=5, d_2=5, d_3=5),
        fleets=FleetsConfig(
            A=VehicleConfig(**vehicle, **lift),
            B=VehicleConfig(**vehicle, **lift),
            C=VehicleConfig(**vehicle),
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        run=RunConfig(warm_up=0, observation_duration=7200, seed=42),
    )
    config = prepare_demand(config).config
    shares = demand_shares(config)
    report = size(DemandSummary.from_config(config, pallet_shares=shares), Targets.from_config(config), config)
    assert report.ok and report.config is not None
    return report.config


@pytest.mark.timeout(120)  # measured: 6 s on bigboss
def test_the_rack_holds_stock_in_g7s_truckload_plant() -> None:
    """G7: under ``AssignAtRelease`` an order holds its area from its release and fleet B empties the rack as fast as
    fleet A fills it; under ``AssignAtRetrievalStart`` with no margin (W96's rule, ``margin_factor`` 0) the pallets
    wait in the rack until each order's start. Over the same two hours and orders (``StandardTrafficPolicy``, as the
    review ran it), measured on macOS: rack occupancy maximum 6 against 17, mean 1.39 against 5.38 (5.25 with W96's
    first free area, before W111); one of the 4 orders due late under no margin, none under ``AssignAtRelease``. The
    test asserts what W96 is about, a maximum at least twice ``AssignAtRelease``'s and a mean above it (the built-in
    demand's draws are not guaranteed across platforms, W91).

    The reference set's factor 1 (W103) in this plant, whose ``k`` the sizer computed at its default
    ``safety_factor_k`` (1660 s): its window ``2 x T_B(33)`` reaches back past ``k``, so every start is the release and
    the policy assigns when ``AssignAtRelease`` does (companion §15's degenerate case), the dock rule aside (W111):
    measured, a maximum of 6 and a mean of 1.24, no order late. The test asserts the window and a late share at most
    0.2 above ``AssignAtRelease``'s: one run of drawn demand, whose orders can differ on another platform (W91), so a
    bound of no slack would test the draws rather than the policy."""
    config = g7_config()
    found: dict[str, dict[str, float]] = {}
    rules: dict[str, Any] = {
        "AssignAtRelease": "AssignAtRelease",
        "no margin": AssignAtRetrievalStart(margin_factor=0),
        "named": "AssignAtRetrievalStart",
    }
    window = 0.0
    for name, rule in rules.items():
        env = plant_environment(config)
        controller = named_controller(config, area_assignment=rule, traffic="StandardTrafficPolicy")
        plant = build_plant(env, config, controller=controller, demand=builtin_demand())
        kpis = plant.attach_kpis()
        plant.run()
        assert env.failure is None
        found[name] = kpis.plant.scalars()
        if name == "named":
            named = controller.area_assignment
            assert isinstance(named, AssignAtRetrievalStart) and named.margin_factor == 1.0
            n_b, t_b = AssignAtRetrievalStart._measure(plant.coordinator.view)
            window = 2 * (33 // 3) * -(-3 // n_b) * t_b
    release, start = found["AssignAtRelease"], found["no margin"]
    assert start["coordinator/rack_occupancy_max"] >= 2 * release["coordinator/rack_occupancy_max"] > 0
    assert start["coordinator/rack_occupancy_mean"] > release["coordinator/rack_occupancy_mean"] > 0
    assert window >= float(config.production.k) == 1660.0
    late = {name: kpis.get("coordinator/late_share", 0.0) for name, kpis in found.items()}  # absent with none due
    assert late["named"] <= late["AssignAtRelease"] + 0.2


class DockChecked(AssignAtRetrievalStart):
    """The reference set's policy, checking at each choice of an area against the plant's own record (W111): its
    committed count of each dock equals the length of ``coordinator.dock_queue(dock)`` (the orders assigned to the
    dock's areas until their truck leaves), and the chosen area's dock has the least of them among the docks with a
    free area."""

    def __init__(self) -> None:
        super().__init__()
        self.plant: Any = None
        self.choices: list[tuple[Any, Any]] = []

    def area(self, view: PlantView, free: tuple[Any, ...]) -> Any:  # ty: ignore[invalid-method-override]
        chosen = super().area(view, free)
        queues = {dock: len(self.plant.coordinator.dock_queue(dock)) for dock in view.docks()}
        own = {dock: sum(1 for order in view.orders() if order.dock is dock) for dock in view.docks()}
        assert own == queues
        assert queues[view.dock_of(chosen)] == min(queues[view.dock_of(area)] for area in free)
        self.choices.append((free[0], chosen))
        return chosen


@pytest.mark.timeout(180)  # measured: 26 s on bigboss
def test_the_dock_rule_in_a_built_plant_of_two_docks() -> None:
    """W111 in a built plant: SR-04's two docks of two areas each, five days from a warm-up of 0 (its lead time is two
    to four days) under the reference set's names. At every choice the policy's committed count of each dock is the
    coordinator's dock queue and the chosen dock has the least of it; the rule is exercised, choosing an area other
    than the first free one at least once (a dock read of another type than the view's would count nothing and fall
    back to first-free)."""
    config = sr04_config().with_overrides({"run.warm_up": 0, "run.observation_duration": 432000})
    rule = DockChecked()
    env = plant_environment(config)
    plant = build_plant(
        env,
        config,
        controller=named_controller(config, area_assignment=rule, traffic="WaitOnly"),
        demand=builtin_demand(composer=FixedComposer()),
    )
    rule.plant = plant
    plant.run()
    assert env.failure is None
    assert len(rule.choices) >= 10
    assert any(first is not chosen for first, chosen in rule.choices)
