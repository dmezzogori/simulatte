"""The plant's built-in demand generator and its custom composers: the times and compositions of the orders, the
factory's check of what it can serve, automatic profiles saved and used again, and the streams each part draws from.

No test pins a generated order across interpreters: drawn orders are compared with orders drawn in this process
from the same seed; pinned times come from constant laws.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.events import RunFailed
from simulatte.intralogistics.events import MissionConcluded
from simulatte.intralogistics.plant import (
    BatchAssigned,
    BuiltinDemand,
    BuiltinGenerator,
    ConfigError,
    CustomComposer,
    DemandContext,
    DemandError,
    Dist,
    Order,
    OrderIssued,
    OrderReleased,
    Plant,
    PlantConfig,
    Profile,
    ProfileComposer,
    Profiles,
    ProfileSpec,
    build_plant,
    builtin_demand,
    construct_profiles,
    demand_shares,
    plant_environment,
    prepare_demand,
    size,
)
from simulatte.intralogistics.plant import generator as generator_module
from simulatte.intralogistics.plant.coordinator import Coordinator
from simulatte.intralogistics.plant.profiles import exact_shares, fingerprint
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    FixedComposer,
    checked_run,
    idle_controller,
    recorded,
    sr01_config,
    sr01_sizing_base,
)
from tests.intralogistics.plant.test_sizing import SR01_SIZING

STEPS = 200_000
"""The cap of SimPy steps of one run of these tests."""

SR01 = sr01_config()
COMPOSITION = (("S1", 4), ("S2", 2))


def plant_of(
    config: PlantConfig,
    composer: Any = None,
    *,
    controller: Any = None,
    seed: int | None = None,
    debug: bool = False,
) -> Plant:
    """The plant of `config` (on `seed` when given) with the built-in demand and `controller`, ``idle_controller()`` by
    default."""
    if seed is not None:
        config = config.replace("run.seed", seed)
    return build_plant(
        plant_environment(config, debug=debug),
        config,
        controller=idle_controller() if controller is None else controller,
        demand=builtin_demand(composer=composer),
    )


def custom(config: PlantConfig, identity: str, **laws: Dist) -> PlantConfig:
    """`config` with the custom composer record `identity` version ``1`` and the demand laws `laws`."""
    values: dict[str, Any] = {"demand.composition": CustomComposer(identity, "1", {})}
    values.update({f"demand.{name}": law for name, law in laws.items()})
    return config.with_overrides(values)


def automatic(
    code: Sequence[str],
    pallet: Sequence[str],
    *,
    profile_count: int,
    lo: int,
    hi: int,
    seed: int,
    ratio: str | None = None,
    **laws: Dist,
) -> PlantConfig:
    """The small reference plant with automatic profiles over the 12 SKUs ``"1"`` ... ``"12"``, simplified mode at 45 %
    (its default), ``class_share_ratio`` `ratio` (2 by default), and the demand laws `laws`."""
    composition = Profiles(
        profile_count=profile_count,
        profile_mode="automatic",
        code_shares=dict(zip("ABC", (Decimal(x) for x in code), strict=True)),
        pallet_shares=dict(zip("ABC", (Decimal(x) for x in pallet), strict=True)),
        profiles_per_sku_min=lo,
        profiles_per_sku_max=hi,
        class_share_ratio=None if ratio is None else Decimal(ratio),
        profile_seed=seed,
        concentration_mode="simplified",
    )
    values: dict[str, Any] = {"demand.composition": composition, "demand.skus": None, "demand.sku_count": 12}
    values.update({f"demand.{name}": law for name, law in laws.items()})
    return SR01.with_overrides(values)


def automatic_profiles_config() -> PlantConfig:
    """The plant with automatic profiles that most tests here prepare: code shares 0.2, 0.3, 0.5, pallet shares 0.5,
    0.3, 0.2, four profiles, degrees 1 to 2, ``profile_seed`` 9960710, ``Q`` 6, interarrival exponential(600)."""
    return automatic(
        ("0.2", "0.3", "0.5"),
        ("0.5", "0.3", "0.2"),
        profile_count=4,
        lo=1,
        hi=2,
        seed=9960710,
        order_interarrival_time=Dist.exponential(600),
    )


def traced(plant: Plant) -> tuple[Order, ...]:
    return plant.demand_trace.orders


def times(orders: Sequence[Order]) -> list[tuple[float, float, float]]:
    return [(order.issue, order.appointment, order.deviation) for order in orders]


# --- the reference plant's demand from the built-in generator --------------------------------------------------------


def test_sr01_demand_from_the_builtin_generator() -> None:
    """The small reference plant built with ``builtin_demand(composer=FixedComposer())`` issues its five orders at
    600 ... 3000 s, with the dates of its fixed demand, 30 pallets (20 S1, 10 S2) and the orders due within the hour 1
    and 2; and the sizer, given the demand's shares, gives the plant's worked sizing (``SR01_SIZING``),
    ``k_reference`` 484 and ``k`` 1200."""
    plant = plant_of(SR01, FixedComposer())
    issued, failed = recorded(plant, OrderIssued), recorded(plant, RunFailed)
    steps = checked_run(plant, steps=STEPS)()
    assert steps < STEPS and failed == [] and plant.env.failure is None and plant.env.now == 3600.0

    issues = [600.0, 1200.0, 1800.0, 2400.0, 3000.0]
    assert [event.t for event in issued] == issues
    assert [event.order for event in issued] == [f"order-{n}" for n in range(1, 6)]
    assert [event.appointment for event in issued] == [1800.0, 2400.0, 3000.0, 3600.0, 4200.0]
    assert [event.deadline for event in issued] == [2400.0, 3000.0, 3600.0, 4200.0, 4800.0]
    assert {event.composition for event in issued} == {COMPOSITION}
    assert [order.release for order in plant.orders()] == issues

    trace = traced(plant)
    assert len(trace) == 5 and {order.profile for order in trace} == {None}
    pallets: Counter[str] = Counter()
    for order in trace:
        for sku, quantity in order.composition:
            pallets[sku] += quantity
    assert pallets == {"S1": 20, "S2": 10} and pallets.total() == 30
    assert [order.sequence for order in trace if 0.0 <= order.deadline < 3600.0] == [1, 2]

    base = sr01_sizing_base()
    shares = demand_shares(base, composer=FixedComposer())
    assert shares is None  # FixedComposer declares no shares; the plant's SKUs share one production time
    report = size(base, pallet_shares=shares)
    assert report.ok, report.errors
    assert dict(report.values) == {name: Fraction(value) for name, value in SR01_SIZING.items()}
    assert report.values["k_reference"] == 484 and report.values["k"] == 1200


def test_arrivals_start_after_the_first_gap() -> None:
    """The first order is issued one interarrival after 0: with a constant interarrival of 5 s the first order is issued
    at 5, none at 0; the warm-up of 12 s does not restart the demand (15, not 17); with ``k`` 600 order 1 is released
    and its first batch assigned at ``appointment - k`` = 605."""
    config = SR01.with_overrides(
        {"demand.order_interarrival_time": Dist.constant(5), "run.warm_up": 12, "production.k": 600}
    )
    plant = plant_of(config, FixedComposer())
    issued = recorded(plant, OrderIssued)
    released, batches = recorded(plant, OrderReleased), recorded(plant, BatchAssigned)
    checked_run(plant, steps=STEPS, until=620.0)()
    issues = [event.t for event in issued]
    assert issues[:4] == [5.0, 10.0, 15.0, 20.0]
    assert issues == [5.0 * n for n in range(1, len(issues) + 1)]
    assert 0.0 not in issues and 17.0 not in issues
    first_release = next(event for event in released if event.order == "order-1")
    first_batch = next(event for event in batches if event.order == "order-1")
    assert first_release.t == first_release.release == 605.0
    assert first_batch.t == 605.0 and (first_batch.sku, first_batch.quantity) == ("S1", 4)


# --- custom composers ------------------------------------------------------------------------------------------------


@dataclass
class Returning:
    """A composer named `identity` that returns `output` for every order and draws nothing."""

    identity: str
    output: Any
    version: str = "1"

    def compose(self, **arguments: Any) -> Any:
        return self.output


DRAWN_LAWS = {"order_interarrival_time": Dist.exponential(600), "order_lead_time": Dist.uniform(1200, 1800)}
COMPOSER_SEED = 9960610

INVALID = {
    "duplicates": ([("S1", 3), ("S1", 3)], (("S1", 3), ("S1", 3)), "SKUs are distinct"),
    "unknown": ([("S1", 4), ("S9", 2)], (("S1", 4), ("S9", 2)), "SKUs are known"),
    "total 5": ([("S1", 3), ("S2", 2)], (("S1", 3), ("S2", 2)), "q = Q"),
    # the zero is removed without reordering, and the duplicate it leaves is the intake's to report
    "zero between duplicates": ([("S1", 2), ("S2", 0), ("S1", 4)], (("S1", 2), ("S1", 4)), "SKUs are distinct"),
    # False is not the integer 0, so it is kept and reported as a quantity that is not a positive integer
    "False": ([("S1", 6), ("S2", False)], (("S1", 6), ("S2", False)), "quantities are positive integers"),
}


@pytest.mark.parametrize("case", list(INVALID))
def test_an_invalid_output_of_a_custom_composer_is_a_demand_error(case: str) -> None:
    """An output that is not a valid composition (distinct known SKUs, positive integer quantities that sum to ``Q``)
    reaches the intake, which stops the run with a demand error naming
    ``custom:<identity>@1``, order 1, the output and the constraint; no ``run.failed``."""
    output, composition, constraint = INVALID[case]
    identity = case.replace(" ", "-")
    config = custom(SR01, identity, **DRAWN_LAWS)
    plant = plant_of(config, Returning(identity, output), seed=COMPOSER_SEED)
    failed = recorded(plant, RunFailed)
    with pytest.raises(DemandError) as caught:
        checked_run(plant, steps=STEPS)()
    error = caught.value
    assert (error.generator, error.order) == (f"custom:{identity}@1", 1)
    assert error.output.startswith("Order(sequence=1, ") and f"composition={composition!r}" in error.output
    assert error.constraint.startswith(constraint), error.constraint
    assert failed == [] and plant.env.failure is None
    assert plant.orders() == ()


def test_a_valid_output_keeps_its_order_and_the_times_of_another_composer() -> None:
    """A composer returning ``[(S2, 2), (S1, 4)]`` gives orders with S2 before S1, whose first batch is S2's;
    and the issue, appointment and deviation of every order equal those of the same seed with ``FixedComposer``
    (replacing the composer changes no other draw: each part of an order has its own stream)."""
    reversed_config = custom(SR01, "reversed", **DRAWN_LAWS)
    plant = plant_of(reversed_config, Returning("reversed", [("S2", 2), ("S1", 4)]), seed=COMPOSER_SEED)
    batches = recorded(plant, BatchAssigned)
    checked_run(plant, steps=STEPS)()
    orders = traced(plant)
    assert orders and {order.composition for order in orders} == {(("S2", 2), ("S1", 4))}
    first = {}
    for event in batches:
        first.setdefault(event.order, event.sku)
    assert first and set(first.values()) == {"S2"}

    fixed = plant_of(
        SR01.with_overrides({f"demand.{k}": v for k, v in DRAWN_LAWS.items()}), FixedComposer(), seed=COMPOSER_SEED
    )
    checked_run(fixed, steps=STEPS)()
    assert times(traced(fixed)) == times(orders)
    assert {order.composition for order in traced(fixed)} == {COMPOSITION}

    # A composer that draws from demand.composition changes no time of the orders.
    drawing = plant_of(custom(SR01, "split", **DRAWN_LAWS), Splitting(), seed=COMPOSER_SEED)
    checked_run(drawing, steps=STEPS)()
    untouched = plant_of(custom(SR01, "split", **DRAWN_LAWS), Splitting(), seed=COMPOSER_SEED).env
    assert drawing.env.rng("demand.composition").getstate() != untouched.rng("demand.composition").getstate()
    assert times(traced(drawing)) == times(traced(fixed))


@pytest.mark.parametrize("output", [42, "S1", None, b"S1"], ids=["int", "str", "None", "bytes"])
def test_an_output_that_is_neither_pairs_nor_a_mapping_is_raised_by_the_generator(output: Any) -> None:
    """The generator itself raises, when it draws the order (one interarrival before its issue)."""
    plant = plant_of(custom(SR01, "odd"), Returning("odd", output))
    with pytest.raises(DemandError) as caught:
        checked_run(plant, steps=STEPS)()
    error = caught.value
    assert (error.generator, error.order, error.output) == ("custom:odd@1", 1, repr(output))
    assert error.constraint == "a sequence of (SKU, quantity) pairs or a mapping"
    assert plant.env.now == 0.0


def context_of(config: PlantConfig, seed: int = 9960620) -> DemandContext:
    """The context the builder would give a generator of `config` on `seed`."""
    c = config.with_defaults()
    assert c.demand.skus is not None and c.demand.Q is not None
    return DemandContext(
        skus=tuple(record.id for record in c.demand.skus),
        Q=c.demand.Q,
        config=c.demand,
        k=float(c.production.k or 0),
        _env=Environment(seed=seed),
    )


def test_a_mapping_is_read_in_its_order_and_lists_become_tuples() -> None:
    """A composer's output: a mapping is read in its order; every entry that is a list becomes a tuple; zeros (the
    integer 0) are removed without reordering; the profile is None with a composer."""
    config = custom(SR01, "mapping")
    generator = BuiltinDemand(composer=Returning("mapping", {"S2": 2, "S1": 0, "S3": 4}))(context_of(config))
    order = generator.next_order()
    assert order.composition == (("S2", 2), ("S3", 4)) and order.profile is None
    generator = BuiltinDemand(composer=Returning("mapping", [["S2", 0], ["S1", 6], ("S2",), "S3"]))(context_of(config))
    assert generator.next_order().composition == (("S1", 6), ("S2",), "S3")  # the intake reports what is not a pair
    generator = BuiltinDemand(composer=FixedComposer())(context_of(SR01))
    order = generator.next_order()
    assert order.composition == COMPOSITION and type(order.composition[0]) is tuple
    assert (generator.name, generator.quantity) == ("custom:fixed@1", 6)


def test_the_times_of_an_order() -> None:
    """``issue_n = issue_(n-1) + delta_n`` from ``issue_0 = 0``; ``appointment = issue + L`` (the float
    sum), ``deadline = appointment + loading_time_allowance``; the deviation as drawn."""
    config = SR01.with_overrides(
        {
            "demand.order_interarrival_time": Dist.exponential(600),
            "demand.order_lead_time": Dist.uniform(1200, 1800),
            "demand.arrival_deviation": Dist.triangular(-100, 0, 100),
        }
    )
    context = context_of(config)
    generator = BuiltinDemand(composer=FixedComposer())(context)
    orders = [generator.next_order() for _ in range(50)]
    streams = Environment(seed=9960620)
    interarrival, lead = streams.rng("demand.interarrival"), streams.rng("demand.lead_time")
    deviation = streams.rng("demand.deviation")
    issue = 0.0
    for n, order in enumerate(orders, start=1):
        issue += interarrival.expovariate(1 / 600)
        appointment = issue + lead.uniform(1200.0, 1800.0)
        assert order.sequence == n and order.issue == issue and order.appointment == appointment
        assert order.deviation == deviation.triangular(-100.0, 100.0, 0.0)
        assert order.deadline == appointment + 600.0


# --- the factory's check ---------------------------------------------------------------------------------------------


def problems_of(config: PlantConfig, composer: Any = None) -> list[tuple[str, str]]:
    with pytest.raises(ConfigError) as caught:
        BuiltinDemand(composer=composer).check(config)
    return [(problem.path, problem.rule) for problem in caught.value.problems]


def manual(*specs: ProfileSpec, mode: str = "advanced", **settings: Any) -> PlantConfig:
    return SR01.replace(
        "demand.composition",
        Profiles(profile_count=len(specs), profile_mode="manual", profiles=specs, concentration_mode=mode, **settings),
    )


def test_check_accepts_what_it_can_serve() -> None:
    BuiltinDemand(composer=FixedComposer()).check(SR01)
    two = ProfileSpec("P1", ("S1", "S2"), (Decimal(1), Decimal(1)), Decimal(1), Decimal(2))
    BuiltinDemand().check(manual(two))
    BuiltinDemand().check(prepare_demand(automatic_profiles_config()).config)


def test_check_refuses_each_case() -> None:
    """Each refusal of the factory's ``check``, listed with its path and rule."""
    base = "demand.composition"
    assert problems_of(SR01.replace(base, None)) == [(base, "missing_composition")]
    assert problems_of(SR01) == [(base, "custom_composer")]  # a custom record and no composer
    assert problems_of(SR01, Returning("other", None)) == [(f"{base}.identity", "custom_composer")]
    assert problems_of(SR01, Returning("fixed", None, version="2")) == [(f"{base}.version", "custom_composer")]
    assert problems_of(SR01, Returning("other", None, version="2")) == [
        (f"{base}.identity", "custom_composer"),
        (f"{base}.version", "custom_composer"),
    ]
    prepared = prepare_demand(automatic_profiles_config()).config
    assert problems_of(prepared, FixedComposer()) == [(base, "custom_composer")]  # profiles and a composer
    # automatic mode, unsaved: the profiles are constructed once and saved, not at each run
    assert problems_of(automatic_profiles_config()) == [(f"{base}.construction", "stale_construction")]
    # simplified mode, no calibration and a profile without alpha
    no_alpha = ProfileSpec("P1", ("S1", "S2"), (Decimal(1), Decimal(1)), Decimal(1))
    assert problems_of(manual(no_alpha, mode="simplified")) == [
        (f"{base}.calibration", "stale_calibration"),
        (f"{base}.profiles.0.alpha", "missing_alpha"),
    ]
    # automatic and advanced mode: the saved profiles hold their alpha, and no calibration is needed
    BuiltinDemand().check(prepared.replace(f"{base}.concentration_mode", "advanced"))
    # a calibration, and a weight that is not a number: the current fingerprint cannot be made, the calibration is
    # stale (validate reports the weight)
    calibrated = prepare_demand(manual(no_alpha, mode="simplified")).config
    BuiltinDemand().check(calibrated)
    assert problems_of(calibrated.replace(f"{base}.profiles.0.weights.1", True)) == [
        (f"{base}.calibration", "stale_calibration")
    ]
    # simplified mode, a stale calibration
    weight = prepared.get(f"{base}.profiles.0.weights.0")
    stale = prepared.replace(f"{base}.profiles.0.weights.0", weight * 3)
    assert problems_of(stale) == [(f"{base}.calibration", "stale_calibration")]
    # simplified mode, a target that is not the calibration's: the run would draw demand calibrated to 45 %
    assert problems_of(prepared.replace(f"{base}.mono_sku_percentage", Decimal(80))) == [
        (f"{base}.calibration", "stale_calibration")
    ]
    BuiltinDemand().check(prepared.replace(f"{base}.mono_sku_percentage", Decimal("45.0")))  # the same target
    # simplified mode, concentrations that are not the calibration's
    negative = prepared
    for i in range(4):
        negative = negative.replace(f"{base}.profiles.{i}.alpha", Decimal(-1))
    assert problems_of(negative) == [(f"{base}.profiles.{i}.alpha", "stale_calibration") for i in range(4)]
    # values that are not numbers, and a record whose bases are not one per profile, are stale too
    assert problems_of(prepared.replace(f"{base}.mono_sku_percentage", True)) == [
        (f"{base}.calibration", "stale_calibration")
    ]
    assert problems_of(prepared.replace(f"{base}.profiles.1.alpha", True)) == [
        (f"{base}.profiles.1.alpha", "stale_calibration")
    ]
    bases = prepared.get(f"{base}.calibration.bases")
    assert problems_of(prepared.replace(f"{base}.calibration.bases", bases[:-1])) == [
        (f"{base}.profiles.{i}.alpha", "stale_calibration") for i in range(4)
    ]
    # an absent alpha is reported once, as a missing concentration
    assert problems_of(prepared.replace(f"{base}.profiles.3.alpha", None)) == [
        (f"{base}.profiles.3.alpha", "missing_alpha")
    ]
    alpha = prepared.get(f"{base}.profiles.2.alpha")
    assert problems_of(prepared.replace(f"{base}.profiles.2.alpha", alpha * 2)) == [
        (f"{base}.profiles.2.alpha", "stale_calibration")
    ]


def test_check_validates_the_saved_profiles_of_automatic_mode() -> None:
    """``validate`` reads the saved profiles only in manual mode: in automatic mode ``check`` applies the checks
    of manual profiles to them, and lists every problem at once."""
    base = "demand.composition.profiles"
    prepared = prepare_demand(automatic_profiles_config()).config
    profiles = prepared.demand.composition.profiles  # type: ignore[union-attr]
    assert profiles is not None
    broken = (
        prepared.replace(f"{base}.0.skus", ("1", "13", *profiles[0].skus[1:]))
        .replace(f"{base}.1.weights.0", Decimal(0))
        .replace(f"{base}.2.probability", Decimal("0.9"))
    )
    found = problems_of(broken)
    assert (f"{base}.0.skus", "profile_record") in found
    assert (f"{base}.1.weights.0", "profile_record") in found
    assert (base, "shares_sum") in found
    assert (
        "demand.composition.calibration",
        "stale_calibration",
    ) in found  # every problem, the stale calibration with them
    with pytest.raises(ConfigError) as caught:
        BuiltinDemand().check(broken)
    assert any("13" in problem.constraint for problem in caught.value.problems)
    with pytest.raises(ConfigError) as caught:
        prepare_demand(broken)  # the saved profiles are checked before they are used
    assert {(p.path, p.rule) for p in caught.value.problems} == set(found) - {
        ("demand.composition.calibration", "stale_calibration")
    }
    no_list = prepared.replace(base, 5)
    assert problems_of(no_list) == [(base, "profile_record")]
    with pytest.raises(ConfigError) as caught:
        prepare_demand(no_list)
    assert [(p.path, p.rule) for p in caught.value.problems] == [(base, "profile_record")]


def test_saved_profiles_without_their_record_are_refused_not_rebuilt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Saved profiles without their construction record are refused by ``check`` and by ``prepare_demand``
    alike; ``prepare_demand`` neither constructs again nor discards them."""
    config = prepare_demand(automatic_profiles_config()).config.replace("demand.composition.construction", None)
    assert problems_of(config) == [("demand.composition.construction", "stale_construction")]

    def refuse(config: PlantConfig) -> Any:
        raise AssertionError("profiles constructed again")

    monkeypatch.setattr(generator_module, "construct_profiles", refuse)
    with pytest.raises(ConfigError) as caught:
        prepare_demand(config)
    assert [(p.path, p.rule) for p in caught.value.problems] == [
        ("demand.composition.construction", "stale_construction")
    ]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("base_alpha_min", Decimal(3)),
        ("base_alpha_max", Decimal(20)),
        ("scale_alpha_min", Decimal("0.00001")),
        ("scale_alpha_max", Decimal(1000)),
        ("max_iterations_alpha", 50),
        ("mono_tolerance", Decimal("1E-9")),
    ],
)
def test_check_refuses_a_calibration_made_under_other_parameters(name: str, value: Any) -> None:
    """An edit of a parameter of the bases or of the search makes the
    calibration stale, since its fingerprint covers them; ``prepare_demand`` calibrates again under the edit."""
    base = "demand.composition"
    edited = prepare_demand(automatic_profiles_config()).config.replace(f"{base}.{name}", value)
    assert problems_of(edited) == [(f"{base}.calibration", "stale_calibration")]
    BuiltinDemand().check(prepare_demand(edited).config)


def test_the_reported_edit_of_base_alpha_min_changes_the_concentrations() -> None:
    """``base_alpha_min`` 3 on the prepared plant, which would run with concentrations computed under another value,
    is refused, and preparing again gives other concentrations."""
    path = "demand.composition.base_alpha_min"
    prepared = prepare_demand(automatic_profiles_config()).config
    edited = prepared.replace(path, Decimal(3))
    assert problems_of(edited) == [("demand.composition.calibration", "stale_calibration")]
    again = prepare_demand(edited).config
    before, after = (c.demand.composition.profiles for c in (prepared, again))  # type: ignore[union-attr]
    assert before is not None and after is not None
    assert [spec.alpha for spec in before] != [spec.alpha for spec in after]


def stale_cases(prepared: PlantConfig) -> list[tuple[PlantConfig, str]]:
    """The prepared configuration with one construction parameter edited, each with the path refused."""
    base = "demand.composition"
    record = prepared.demand.composition.construction  # type: ignore[union-attr]
    assert record is not None
    high = max(record.degrees.values())
    cases = [
        (prepared.replace(f"{base}.profile_seed", 9960711), f"{base}.profile_seed"),
        (
            prepared.replace(f"{base}.code_shares", {"A": Decimal("0.25"), "B": Decimal("0.25"), "C": Decimal("0.5")}),
            f"{base}.code_shares",
        ),
        (
            prepared.replace(f"{base}.pallet_shares", {"A": Decimal("0.4"), "B": Decimal("0.4"), "C": Decimal("0.2")}),
            f"{base}.pallet_shares",
        ),
        (prepared.replace(f"{base}.class_share_ratio", Decimal(3)), f"{base}.class_share_ratio"),
        (prepared.replace(f"{base}.profile_count", 5), f"{base}.profile_count"),
        (
            prepared.replace(f"{base}.profiles_per_sku_min", high + 1).replace(
                f"{base}.profiles_per_sku_max", high + 1
            ),
            f"{base}.profiles_per_sku_min",
        ),
        # a construction that took more attempts than the current limit admits (this one took one, the least limit)
        (prepared.replace(f"{base}.construction.attempts", 501), f"{base}.max_profile_attempts"),
        (prepared.replace("demand.sku_count", 13), "demand.skus"),
    ]
    if high > 1:
        cases.append((prepared.replace(f"{base}.profiles_per_sku_max", high - 1), f"{base}.profiles_per_sku_max"))
    return cases


def test_check_refuses_a_construction_made_under_other_parameters() -> None:
    """The construction record is compared with the current
    parameters, and an edit of one the saved profiles were constructed under is refused by ``check``, naming it. Not
    recorded and so not checked: ``share_split_concentration``, and bounds per SKU that keep every degree."""
    prepared = prepare_demand(automatic_profiles_config()).config
    for config, path in stale_cases(prepared):
        assert problems_of(config) == [(path, "stale_construction")], path
    base = "demand.composition"
    BuiltinDemand().check(prepared.replace(f"{base}.share_split_concentration", Decimal(5)))
    BuiltinDemand().check(prepared.replace(f"{base}.profiles_per_sku_max", 4))
    BuiltinDemand().check(prepared.replace(f"{base}.max_profile_attempts", 1))
    BuiltinDemand().check(prepared.replace(f"{base}.class_share_ratio", Decimal("2.0")))  # the same value
    # values that do not validate are validate's to report, not compared with the record
    half = Decimal("0.5")
    for name, value in (
        ("code_shares", None),
        ("code_shares", {"A": half, "B": half, "C": half}),
        ("pallet_shares", {"A": half, "B": half}),
    ):
        BuiltinDemand().check(prepared.replace(f"{base}.{name}", value))


def test_the_construction_record_is_checked_in_automatic_mode_only() -> None:
    """In advanced mode, where the concentrations are given, the profiles are still constructed, so an edited
    parameter makes their record stale as in simplified mode. Manual profiles were not constructed under any parameter:
    a record that stays beside them is not read."""
    base = "demand.composition"
    simplified = prepare_demand(automatic_profiles_config()).config
    advanced = simplified.replace(f"{base}.concentration_mode", "advanced")
    BuiltinDemand().check(advanced)
    for config, path in stale_cases(advanced):
        assert problems_of(config) == [(path, "stale_construction")], path
        with pytest.raises(ConfigError) as caught:
            prepare_demand(config)
        assert [(p.path, p.rule) for p in caught.value.problems] == [(path, "stale_construction")], path
        for mode in ("simplified", "advanced"):
            BuiltinDemand().check(
                config.replace(f"{base}.profile_mode", "manual").replace(f"{base}.concentration_mode", mode)
            )


def test_prepare_demand_refuses_a_stale_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    """Given a stale construction, ``prepare_demand`` raises the problem ``check`` gives, keeps nothing and
    constructs nothing; with the profiles, the construction and the calibration removed it constructs anew, and the
    deviations are measured against the new targets."""
    base = "demand.composition"
    prepared = prepare_demand(automatic_profiles_config()).config
    real = generator_module.construct_profiles

    def refuse(config: PlantConfig) -> Any:
        raise AssertionError("profiles constructed again")

    monkeypatch.setattr(generator_module, "construct_profiles", refuse)
    for config, path in stale_cases(prepared):
        with pytest.raises(ConfigError) as caught:
            prepare_demand(config)
        assert [(p.path, p.rule) for p in caught.value.problems] == [(path, "stale_construction")], path
        assert "replace demand.composition.profiles" in caught.value.problems[0].constraint
    monkeypatch.setattr(generator_module, "construct_profiles", real)
    shares = {"A": Decimal("0.4"), "B": Decimal("0.4"), "C": Decimal("0.2")}
    edited = prepared.replace(f"{base}.pallet_shares", shares)
    for name in ("profiles", "construction", "calibration"):
        edited = edited.replace(f"{base}.{name}", None)
    again = prepare_demand(edited)
    BuiltinDemand().check(again.config)
    deviations = {d.key: d for d in again.report.deviations}
    for c, share in shares.items():
        assert deviations[f"class:{c}"].target == Fraction(share)


def test_a_tie_of_the_targets_stays_a_tie() -> None:
    """The notice of overlapping classes counts ties: with ``class_share_ratio`` 1 and classes A and B of equal pallet
    shares and counts, every target of A equals every target of B, as the construction records it. The saved weights
    are the decimal text of floats, so the exact shares of a construction may break the tie either way; within the
    tolerance of 1e-12 the report keeps the notice. The seed whose rounding puts the minimum of A above the maximum of B
    is searched at run time; on an interpreter where no seed of 9960700 to 9960799 does, the test is skipped, since what
    it checks depends on the draws (``test_shares_within_the_tolerance_are_tied_for_the_notice`` checks the same rule
    without draws)."""
    found = None
    for seed in range(9960700, 9960800):
        config = automatic(
            ("0.25", "0.25", "0.5"), ("0.3", "0.3", "0.4"), profile_count=4, lo=1, hi=2, seed=seed, ratio="1"
        )
        construction = construct_profiles(config)
        classes, targets = construction.record.classes, construction.record.targets
        assert len({targets[sku] for sku, c in classes.items() if c in ("A", "B")}) == 1
        shares = exact_shares(construction.profiles)
        low_a = min(shares.get(sku, Fraction(0)) for sku, c in classes.items() if c == "A")
        high_b = max(shares.get(sku, Fraction(0)) for sku, c in classes.items() if c == "B")
        if low_a > high_b:
            found = config
            break
    if found is None:
        pytest.skip("no seed of 9960700 to 9960799 rounds the saved weights so that the tie breaks upwards here")
    notices = [p for p in prepare_demand(found).report.notices if p.rule == "class_share_order"]
    assert any("class A" in p.constraint and "class B" in p.constraint for p in notices)


def test_the_ranking_keeps_master_order_in_a_tie() -> None:
    """With ``class_share_ratio`` 1 every SKU of a class has the same target,
    and the floats of the expected summary order a class by their rounding. The ranking is by exact share with ties
    within 1e-12 in master order, so it is the plant's master order (classes A, B and C of decreasing target). A seed
    whose float order differs is searched at run time; ``test_demand_report.py`` checks the rule without draws."""
    for seed in range(9960700, 9960800):
        config = automatic_profiles_config().with_overrides(
            {"demand.composition.class_share_ratio": Decimal(1), "demand.composition.profile_seed": seed}
        )
        report = prepare_demand(config).report
        order = {line.sku: i for i, line in enumerate(report.expected.skus)}
        floats = [line.sku for line in sorted(report.expected.skus, key=lambda line: (-line.share, order[line.sku]))]
        if floats != list(order):
            break
    else:
        pytest.skip("no seed of 9960700 to 9960799 orders a class by rounding here")
    assert [sku for sku, _, _ in report.ranking] == [str(i) for i in range(1, 13)]
    assert [c for _, c, _ in report.ranking] == ["A"] * 2 + ["B"] * 4 + ["C"] * 6


def test_prepare_demand_in_advanced_mode_needs_every_alpha() -> None:
    """Automatic profiles in advanced mode are constructed without concentrations; prepare_demand refuses them,
    listing each profile, rather than invent one."""
    config = automatic_profiles_config().replace("demand.composition.concentration_mode", "advanced")
    with pytest.raises(ConfigError) as caught:
        prepare_demand(config)
    assert [(p.path, p.rule) for p in caught.value.problems] == [
        (f"demand.composition.profiles.{z}.alpha", "missing_alpha") for z in range(4)
    ]


def test_build_plant_calls_the_check_and_builds_nothing() -> None:
    config = automatic_profiles_config()
    env = plant_environment(config)
    with pytest.raises(ConfigError, match=r"stale_construction"):
        build_plant(env, config, controller=idle_controller(), demand=builtin_demand())
    assert Coordinator.of(env) is None and env.entities.live() == ()


# --- automatic profiles ----------------------------------------------------------------------------------------------


def mixes(skus: Sequence[str]) -> bool:
    """Whether `skus` hold a one-digit id above "1" and a two-digit id: the supports whose text order is not their
    master order."""
    return any(len(sku) == 1 and sku != "1" for sku in skus) and any(len(sku) == 2 for sku in skus)


def two_digit_ids_config() -> PlantConfig:
    return automatic(("0.25", "0.25", "0.5"), ("0.5", "0.3", "0.2"), profile_count=5, lo=2, hi=2, seed=9960701)


def test_a_construction_is_reproducible_and_keeps_master_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two constructions of one configuration give equal records, supports and attempts; every support is in
    master order (``"10"`` after ``"9"``), without duplicates; 200 orders keep the support order with zeros removed;
    replications use the saved profiles and construct nothing."""
    first, second = construct_profiles(two_digit_ids_config()), construct_profiles(two_digit_ids_config())
    assert first.record == second.record and first.profiles == second.profiles
    assert first.record.attempts == second.record.attempts >= 1
    master = [str(i) for i in range(1, 13)]
    for spec in first.profiles:
        positions = [master.index(sku) for sku in spec.skus]
        assert positions == sorted(positions) and len(set(spec.skus)) == len(spec.skus)
    # The master order differs from the text order only in a support that holds a one-digit id above "1" and a
    # two-digit id ("9" before "10", where text puts "10" first). Whether seed 9960701 draws one depends on the
    # interpreter, so such a construction is searched at run time, and its supports are checked there.
    mixed = None
    for seed in range(9960700, 9960800):
        construction = construct_profiles(two_digit_ids_config().replace("demand.composition.profile_seed", seed))
        mixed = next((spec for spec in construction.profiles if mixes(spec.skus)), None)
        if mixed is not None:
            break
    assert mixed is not None, "no seed of 9960700 to 9960799 draws a support that mixes one- and two-digit ids"
    positions = [master.index(sku) for sku in mixed.skus]
    assert positions == sorted(positions) and list(mixed.skus) != sorted(mixed.skus)  # master, not text, order

    prepared = prepare_demand(two_digit_ids_config())
    config = prepared.config
    composition = config.demand.composition
    assert isinstance(composition, Profiles) and composition.profiles is not None
    assert [(spec.skus, spec.weights, spec.probability) for spec in composition.profiles] == [
        (spec.skus, spec.weights, spec.probability) for spec in first.profiles
    ]
    assert composition.construction == first.record
    assert config.origin("demand.composition.profiles") == "computed"
    assert config.origin("demand.composition.construction") == "computed"
    assert config.origin("demand.composition.calibration") == "computed"

    generator = BuiltinDemand()(context_of(config))
    supports = {z: spec.skus for z, spec in enumerate(composition.profiles, start=1)}
    for _ in range(200):
        order = generator.next_order()
        assert order.profile is not None
        skus = [sku for sku, _ in order.composition]
        support = supports[order.profile]
        assert all(q > 0 for _, q in order.composition) and order.quantity == 6
        assert [support.index(sku) for sku in skus] == sorted(support.index(sku) for sku in skus)

    def refuse(config: PlantConfig) -> Any:
        raise AssertionError("a replication constructed profiles")

    monkeypatch.setattr(generator_module, "construct_profiles", refuse)
    monkeypatch.setattr("simulatte.intralogistics.plant.construction.construct_profiles", refuse)
    for seed in (9960702, 9960703, 9960704):
        plant = plant_of(config, seed=seed)
        checked_run(plant, steps=STEPS)()
        orders = traced(plant)
        assert len(orders) == 5
        for order in orders:
            assert order.profile is not None
            assert {sku for sku, _ in order.composition} <= set(supports[order.profile])


class Keeping(BuiltinDemand):
    """The built-in factory, keeping the generators it makes."""

    def __init__(self) -> None:
        super().__init__()
        self.generators: list[BuiltinGenerator] = []

    def __call__(self, context: DemandContext) -> BuiltinGenerator:
        generator = super().__call__(context)
        self.generators.append(generator)
        return generator


def class_shares(specs: Sequence[ProfileSpec], classes: Mapping[str, str]) -> dict[str, float]:
    found: dict[str, float] = {}
    for sku, share in exact_shares(specs).items():
        found[classes[sku]] = found.get(classes[sku], 0.0) + float(share)
    return found


def test_constructed_shares_replications_and_an_edit() -> None:
    """The class shares of the prepared profiles equal the pallet shares within 1e-12; three replications use
    identical profiles; after one weight is edited the check refuses the stale calibration, ``prepare_demand``
    recalibrates and reports each SKU's and class's deviation from its target, and nothing is rebalanced."""
    prepared = prepare_demand(automatic_profiles_config())
    config = prepared.config
    composition = config.demand.composition
    assert isinstance(composition, Profiles) and composition.profiles and composition.construction
    classes = composition.construction.classes
    for c, target in zip("ABC", (0.5, 0.3, 0.2), strict=True):
        assert class_shares(composition.profiles, classes)[c] == pytest.approx(target, abs=1e-12, rel=1e-12)
        assert prepared.report.expected.class_shares[c] == pytest.approx(target, abs=1e-12, rel=1e-12)
    assert composition.calibration is not None
    assert composition.calibration.fingerprint == fingerprint(composition.profiles, 6, composition)
    assert all(spec.alpha is not None for spec in composition.profiles)
    assert prepared.report.calibration == composition.calibration
    assert prepared.report.construction == composition.construction
    assert len(prepared.report.deviations) == 12 + 3 and prepared.report.warnings == ()
    data = prepared.report.to_dict()
    assert json.loads(json.dumps(data, allow_nan=False)) == data
    assert data["deviations"][0]["key"] == "1" and isinstance(data["deviations"][0]["target"], str)
    assert data["construction"]["seed"] == 9960710

    factory = Keeping()
    for seed in (9960711, 9960712, 9960713):
        replication = config.replace("run.seed", seed)
        plant = build_plant(plant_environment(replication), replication, controller=idle_controller(), demand=factory)
        checked_run(plant, steps=STEPS)()
        assert traced(plant)
    first, second, third = factory.generators
    assert first is not second and first.profiles == second.profiles == third.profiles
    assert first.profiles == tuple(Profile.from_spec(spec, z) for z, spec in enumerate(composition.profiles, start=1))

    # One weight edited by hand, in the first profile of two SKUs or more (in a singleton a weight changes nothing)
    z = next(z for z, spec in enumerate(composition.profiles) if len(spec.skus) > 1)
    path = f"demand.composition.profiles.{z}.weights.0"
    old = composition.profiles[z].weights[0]
    edited = config.replace(path, old * 3)
    with pytest.raises(ConfigError) as caught:
        BuiltinDemand().check(edited)
    assert [(p.path, p.rule) for p in caught.value.problems] == [
        ("demand.composition.calibration", "stale_calibration")
    ]
    again = prepare_demand(edited)
    after = again.config.demand.composition
    assert isinstance(after, Profiles) and after.profiles is not None and after.calibration is not None
    BuiltinDemand().check(again.config)
    assert after.calibration.fingerprint == fingerprint(after.profiles, 6, after) != composition.calibration.fingerprint
    assert after.profiles[z].weights[0] == old * 3
    for y, (before_spec, after_spec) in enumerate(zip(composition.profiles, after.profiles, strict=True)):
        assert after_spec.skus == before_spec.skus and after_spec.probability == before_spec.probability
        assert after_spec.weights[y == z :] == before_spec.weights[y == z :]  # nothing else changed or rebalanced
    assert after.construction == composition.construction
    assert again.config.origin(path) == "given"

    deviations = {d.key: d for d in again.report.deviations}
    assert list(deviations) == [str(i) for i in range(1, 13)] + ["class:A", "class:B", "class:C"]
    edited_sku = composition.profiles[z].skus[0]
    targets = composition.construction.targets
    shares = exact_shares(after.profiles)
    for sku in (str(i) for i in range(1, 13)):
        d = deviations[sku]
        assert d.target == Fraction(targets[sku]) and d.current == shares.get(sku, 0)
        assert d.deviation == d.current - d.target and d.lost is False
    assert deviations[edited_sku].deviation > 1e-6  # its weight tripled in a profile it shares
    for c in "ABC":
        members = [sku for sku, of in composition.construction.classes.items() if of == c]
        d = deviations[f"class:{c}"]
        assert d.target == sum((Fraction(targets[sku]) for sku in members), Fraction(0))
        assert d.deviation == sum((deviations[sku].deviation for sku in members), Fraction(0))


def test_a_lost_share_is_a_warning() -> None:
    """An edit that makes the expected share of a SKU with a positive target zero is warned, not corrected."""
    config = prepare_demand(automatic_profiles_config()).config
    composition = config.demand.composition
    assert isinstance(composition, Profiles) and composition.profiles is not None
    held = {sku for spec in composition.profiles for sku in spec.skus}
    # Every profile gets probability 0 but the first of two SKUs or more (a lone singleton would make every order
    # mono-SKU, which the target of 45 % refuses), so the SKUs outside it lose their share.
    kept = next(z for z, spec in enumerate(composition.profiles) if len(spec.skus) > 1)
    first = composition.profiles[kept]
    edited = config
    for z in range(len(composition.profiles)):
        edited = edited.replace(f"demand.composition.profiles.{z}.probability", Decimal(int(z == kept)))
    report = prepare_demand(edited).report
    lost = {d.key for d in report.deviations if d.lost and not d.key.startswith("class:")}
    assert lost == held - set(first.skus) and lost
    classes = config.demand.composition.construction.classes  # type: ignore[union-attr]
    lost_classes = {f"class:{c}" for c in "ABC" if all(sku in lost for sku, of in classes.items() if of == c)}
    assert {d.key for d in report.deviations if d.lost and d.key.startswith("class:")} == lost_classes
    assert {(p.rule, p.severity) for p in report.warnings} == {("lost_share", "warning")}
    assert len(report.warnings) == len(lost)
    assert all(d.current == 0 for d in report.deviations if d.key in lost)


# --- reproducibility and streams -------------------------------------------------------------------------------------


def test_same_seed_same_orders() -> None:
    """Two runs of one configuration and seed, in one process, issue equal orders; another seed draws other
    orders."""
    config = prepare_demand(automatic_profiles_config()).config
    runs = []
    for seed in (9960630, 9960630, 9960631):
        plant = plant_of(config, seed=seed)
        checked_run(plant, steps=STEPS)()
        runs.append(plant.demand_trace)
    assert runs[0] == runs[1] and runs[0].sha256 == runs[1].sha256
    assert runs[0].orders and runs[0].orders != runs[2].orders


def test_a_new_generator_per_call() -> None:
    """A new generator for every call of the factory, which starts from issue 0."""
    factory = builtin_demand(composer=FixedComposer())
    first, second = factory(context_of(SR01)), factory(context_of(SR01))
    assert isinstance(first, BuiltinGenerator) and first is not second
    assert first.next_order() == second.next_order()
    assert first.next_order().issue == 1200.0


class Recording(random.Random):
    """A stream that appends its name to `log` at each ``random()``."""

    def __init__(self, name: str, log: list[str], seed: int) -> None:
        super().__init__(seed)
        self.name, self.log = name, log

    def random(self) -> float:
        self.log.append(self.name)
        return super().random()


@dataclass(frozen=True)
class RecordingContext(DemandContext):
    """A context whose streams record their draws in `log`, each seeded with its own seed."""

    log: list[str] = field(default_factory=list, compare=False)
    streams: dict[str, Recording] = field(default_factory=dict, compare=False)

    def stream(self, name: str) -> random.Random:
        if name not in self.streams:
            self.streams[name] = Recording(name, self.log, SEEDS[name])
        return self.streams[name]


SEEDS = {"interarrival": 9960640, "composition": 9960641, "lead_time": 9960642, "deviation": 9960643}


def test_components_draw_from_distinct_streams() -> None:
    """Per order the interarrival, the composition, the lead time and the deviation are drawn in that order,
    each from its own stream only: every value equals the one drawn from a plain stream of that seed."""
    config = prepare_demand(
        automatic_profiles_config().with_overrides(
            {"demand.order_lead_time": Dist.uniform(1200, 1800), "demand.arrival_deviation": Dist.uniform(-60, 60)}
        )
    ).config
    plain = context_of(config)
    context = RecordingContext(plain.skus, plain.Q, plain.config, plain.k, _env=plain._env)
    generator = BuiltinDemand()(context)
    orders = [generator.next_order() for _ in range(100)]

    runs: list[str] = []
    for name in context.log:
        if not runs or runs[-1] != name:
            runs.append(name)
    assert runs == ["interarrival", "composition", "lead_time", "deviation"] * 100

    interarrival, lead, deviation = (random.Random(SEEDS[n]) for n in ("interarrival", "lead_time", "deviation"))
    composition = plain.config.composition
    assert isinstance(composition, Profiles) and composition.profiles is not None
    composer = ProfileComposer(
        [Profile.from_spec(spec, z) for z, spec in enumerate(composition.profiles, start=1)], plain.Q
    )
    compositions = random.Random(SEEDS["composition"])
    issue = 0.0
    for order in orders:
        issue += interarrival.expovariate(1 / 600)
        z, drawn = composer.compose(compositions)
        appointment = issue + lead.uniform(1200.0, 1800.0)
        assert (order.issue, order.profile, order.composition) == (issue, z, drawn)
        assert (order.appointment, order.deviation) == (appointment, deviation.uniform(-60.0, 60.0))


@dataclass
class Splitting:
    """A composer that draws the S1 quantity ``randint(1, Q - 1)`` from its stream."""

    identity: str = "split"
    version: str = "1"

    def compose(self, *, Q: int, rng: random.Random, **rest: Any) -> list[tuple[str, int]]:
        first = rng.randint(1, Q - 1)
        return [("S1", first), ("S2", Q - first)]


def test_the_demand_streams_end_equal_under_two_controllers() -> None:
    """In debug mode, the state of each of the four ``demand.*`` streams at the end of a run is the same
    under the controller whose slots decide nothing and under the test policies, and so are the orders."""
    config = custom(
        SR01,
        "split",
        order_interarrival_time=Dist.exponential(600),
        order_lead_time=Dist.uniform(1200, 1800),
        arrival_deviation=Dist.uniform(-600, 0),
    )
    ends, concluded = [], []
    for controller in (idle_controller(), test_controller(config)):
        plant = plant_of(config, Splitting(), controller=controller, seed=9960650, debug=True)
        released, missions = recorded(plant, OrderReleased), recorded(plant, MissionConcluded)
        checked_run(plant, steps=STEPS)()
        assert plant.env.failure is None and released
        names = ("interarrival", "composition", "lead_time", "deviation")
        ends.append(([plant.env.rng(f"demand.{n}").getstate() for n in names], plant.demand_trace))
        concluded.append(len(missions))
    assert ends[0] == ends[1]
    assert concluded[0] == 0 < concluded[1]  # the test policies moved pallets, and the demand drew the same


# --- a lead time equal to k ------------------------------------------------------------------------------------------

LEAD_SEEDS = range(9960720, 9960770)


@pytest.mark.sampled_bundles(every=10)
@pytest.mark.parametrize("deviation", [0, -1200], ids=["deviation 0", "deviation -1200"])
def test_a_lead_equal_to_k_is_never_a_demand_error(deviation: int) -> None:
    """The intake checks an order's times in the forms in which the generator computes them, ``appointment >= issue +
    k`` and ``appointment >= issue - deviation``, so a float sum never refuses an order the laws allow: the small
    reference plant with the lead constant 1200 s equal to ``k`` and exponential interarrivals has, in 50 runs, no
    demand error, and every appointment is ``issue + 1200.0`` as the float sum; the same with the deviation -1200,
    the least the lead allows, so that the actual arrival ``fl(issue + 1200) - 1200`` may fall below the issue."""
    config = SR01.with_overrides(
        {"demand.order_interarrival_time": Dist.exponential(600), "demand.arrival_deviation": Dist.constant(deviation)}
    )
    issued = 0
    for seed in LEAD_SEEDS:
        plant = plant_of(config, FixedComposer(), seed=seed)
        checked_run(plant, steps=STEPS)()
        orders = traced(plant)
        issued += len(orders)
        assert all(order.appointment == order.issue + 1200.0 for order in orders)
        assert all(order.deviation == float(deviation) for order in orders)
    assert issued > 100


# --- demand_shares ---------------------------------------------------------------------------------------------------


@dataclass
class Declaring:
    identity: str = "declaring"
    version: str = "1"
    pallet_shares: Mapping[str, str] = field(default_factory=lambda: {"S1": "2", "S2": "1"})

    def compose(self, **arguments: Any) -> list[tuple[str, int]]:
        return [("S1", 4), ("S2", 2)]


def test_demand_shares() -> None:
    """The exact shares of the saved profiles; a composer's declared shares normalised exactly; else None."""
    prepared = prepare_demand(automatic_profiles_config()).config
    composition = prepared.demand.composition
    assert isinstance(composition, Profiles) and composition.profiles is not None
    assert demand_shares(prepared) == exact_shares(composition.profiles)
    assert demand_shares(automatic_profiles_config()) is None  # automatic mode, nothing saved
    declaring = custom(SR01, "declaring")
    assert demand_shares(declaring, composer=Declaring()) == {"S1": Fraction(2, 3), "S2": Fraction(1, 3)}
    assert demand_shares(declaring) is None
    assert demand_shares(SR01, composer=FixedComposer()) is None
    assert demand_shares(SR01.replace("demand.composition", None)) is None
    with pytest.raises(ValueError, match="positive sum"):
        demand_shares(declaring, composer=Declaring(pallet_shares={"S1": "0"}))


def test_the_generator_refuses_what_check_refuses() -> None:
    """A generator made without its factory's check still refuses a composition it cannot serve."""
    with pytest.raises(ValueError, match="composer"):
        BuiltinDemand()(context_of(SR01))
    with pytest.raises(ValueError, match="composition"):
        BuiltinDemand()(context_of(SR01.replace("demand.composition", None)))
    with pytest.raises(ValueError, match="by profiles"):
        BuiltinDemand(composer=FixedComposer())(context_of(prepare_demand(automatic_profiles_config()).config))
    with pytest.raises(ValueError, match="not saved"):
        BuiltinDemand()(context_of(automatic_profiles_config()))
