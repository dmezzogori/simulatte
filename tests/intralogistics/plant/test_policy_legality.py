"""The legality of the reference policies (companion §15, F-02, F-03, F-13, F-15, F-16, F-34, C-03 to C-05, K-06, A-11,
A-21, A-31, A-33, T-04, E-05, E-09; design W7, W82, W83, W84; plan 4, Task 56): drawn worlds run with one registry
name per slot, drawn uniformly, and no decision of them is invalid.

A world (:func:`world`) draws its plant's network as plan 3's ``test_generated_networks_are_sound`` draws it
(``test_network.random_config``); then, from a stream of its own, the vehicles (1 to 3 per fleet, both management modes
of A and B and of C), ``congestion``, a built-in demand (automatic profiles over 6 SKUs, ``Q`` from 1 to 33, the
mono-SKU target of the stage's calibration rule, an exponential interarrival whose mean keeps S-41's nominal fleet
utilisations below 0.7, ``k`` at least ``k_reference``), the battery (inactive, or active with ``E_max`` that covers the
horizon's travel at full speed) and the policies. It runs 4 simulated hours with ``PlantInvariants``
(:func:`run_world`).

An ``invalid_decision`` or a ``stalled`` fails the test, and so does a wait for a lane zone (F-34: a lane zone among
the wait's resources held by another vehicle) and a deadlock whose diagnosis names a lane zone (P4-D16). A ``deadlock``
elsewhere (a limit of the network outside the rows) and a ``battery_depleted`` (a threshold does not guarantee that a
station is reached, E-09) are outcomes, counted by ``benchmarks/plant_policy_safety.py`` by shape and by traffic,
charging and rest policy; a run that reaches its horizon is a completed run, or one that stood still by the guide's two
rules (W82, ``docs/guides/plant.md``, ``stood_still``, with its ``limit`` of 600 s, a value not measured).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import pytest

from simulatte.failures import RunFailure
from simulatte.intralogistics.events import TrafficWaitStarted
from simulatte.intralogistics.plant import (
    REFERENCE_POLICIES,
    Plant,
    PlantConfig,
    build_plant,
    builtin_demand,
    construct_profiles,
    plant_controller,
    plant_environment,
    prepare_demand,
)
from simulatte.intralogistics.plant.config import Dist, Profiles
from simulatte.intralogistics.plant.sizing import DemandSummary, Targets, size
from tests.intralogistics.plant.support import PlantInvariants, checked_run
from tests.intralogistics.plant.test_network import random_config

SEEDS = range(9960000, 9960040)
"""The legality worlds of the suite (the plan's Global Constraints); the benchmark runs 9961000 onward."""

HORIZON = 14400.0
"""Four simulated hours."""

STEPS = 5_000_000
"""The cap of SimPy steps of one world."""

LIMIT = 600.0
"""The guide's ``limit`` of a standstill (W82), a value not measured."""

UTILISATION = 0.7
"""S-41's nominal utilisation of each fleet stays below this."""

SLOTS_DRAWN = ("area_assignment", "storage", "retrieval", "missions_ab", "missions_c", "rest", "traffic", "routing")
"""The slots drawn for every world; ``charging`` is drawn when the battery is active."""


@dataclass(frozen=True)
class World:
    """A drawn world: its configuration, the registry name of each slot and what was drawn, for the record."""

    seed: int
    config: PlantConfig
    policies: dict[str, str]
    drawn: dict[str, Any]


def _mono_target(config: PlantConfig, Q: int) -> Decimal:
    """The stage's mono-SKU target for the constructed profiles of `config` (D-52, D-53): 100 % when ``Q`` is 1 or every
    active profile has one SKU; else 45 % when it lies inside D-52's theoretical interval ``(sum_z w_z sum_s p_zs^Q,
    1)``; else that interval's midpoint."""
    specs = construct_profiles(config).profiles
    active = [spec for spec in specs if Decimal(spec.probability) > 0]
    if Q == 1 or all(len(spec.skus) == 1 for spec in active):
        return Decimal(100)
    low = math.fsum(
        float(spec.probability) * math.fsum(float(weight) ** Q for weight in spec.weights) for spec in active
    )
    if low < 0.45 < 1.0:
        return Decimal(45)
    return Decimal(repr(round((low + 1.0) / 2 * 100, 6)))


def world(seed: int) -> World:
    """The world of `seed` (see the module's docstring)."""
    base = random_config(seed)
    rng = random.Random(f"{seed}/legality")
    counts = {role: rng.randint(1, 3) for role in "ABC"}
    management_ab = rng.choice(("separate", "shared"))
    management_c = rng.choice(("shared", "dedicated"))
    congestion = rng.choice((True, False))
    Q = rng.randint(1, 33)
    profile_count = rng.randint(1, 4)
    hi = rng.randint(1, min(2, profile_count))
    battery = rng.choice(("inactive", "active"))
    initial = round(rng.uniform(0.25, 1.0), 2)
    u = rng.uniform(0.3, UTILISATION)
    composition = Profiles(
        profile_count=profile_count,
        profile_mode="automatic",
        code_shares={"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")},
        pallet_shares={"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")},
        profiles_per_sku_min=1,
        profiles_per_sku_max=hi,
        profile_seed=seed,
        concentration_mode="simplified",
    )
    values: dict[str, Any] = {
        "demand.skus": None,
        "demand.sku_count": 6,
        "demand.Q": Q,
        "demand.composition": composition,
        "fleets.management_AB": management_ab,
        "fleets.management_C": management_c,
        "network.congestion": congestion,
        **{f"fleets.N_{role}": n for role, n in counts.items()},
        **{f"network.parking_capacity.{role}": n for role, n in counts.items()},
        "run.warm_up": 0,
        "run.observation_duration": HORIZON,
        "run.seed": seed,
    }
    config = base.with_overrides(values)
    target = _mono_target(config, Q)
    config = prepare_demand(config.replace("demand.composition", _with_target(composition, target))).config
    # S-41: the nominal utilisations at a provisional mean interarrival time; they scale with 1 / T
    provisional = config.with_overrides(
        {
            "demand.order_interarrival_time": Dist.exponential(1000),
            "demand.order_lead_time": Dist.constant(10**6),
            "production.k": 1,
        }
    )
    report = size(DemandSummary.from_config(provisional), Targets.from_config(provisional), provisional)
    assert report.values, report.errors
    peak = max(report.utilizations[role] for role in "ABC") * 1000
    T = math.ceil(float(peak) / u)
    k = math.ceil(report.values["k_reference"])
    config = config.with_overrides(
        {
            "demand.order_interarrival_time": Dist.exponential(T),
            "demand.order_lead_time": Dist.constant(k),
            "production.k": k,
        }
    )
    if battery == "active":
        consumption = Decimal("0.0001")
        config = config.with_overrides(
            {
                "energy.battery": "active",
                "energy.E_max": consumption * Decimal(int(HORIZON)) * Decimal("1.25"),
                "energy.consumption_by_meter": consumption,
                "energy.charging_rate": Decimal("0.001"),
                "energy.initial_charge": Decimal(repr(initial)),
            }
        )
    policies = {slot: rng.choice(sorted(REFERENCE_POLICIES[slot])) for slot in SLOTS_DRAWN}
    if battery == "active":
        policies["charging"] = rng.choice(sorted(REFERENCE_POLICIES["charging"]))
    drawn = {
        "layout": config.warehouse.warehouse_layout,
        "N": (config.warehouse.N_x, config.warehouse.N_y),
        "docks": (config.docks.N_docks, config.docks.staging_areas_by_dock),
        "lines": config.production.N_lines,
        "vehicles": counts,
        "management": (management_ab, management_c),
        "congestion": congestion,
        "Q": Q,
        "profiles": (profile_count, hi),
        "mono": str(target),
        "T": T,
        "k": k,
        "utilisation": round(u, 3),
        "battery": battery if battery == "inactive" else f"active from {initial}",
    }
    return World(seed, config, policies, drawn)


def _with_target(composition: Profiles, target: Decimal) -> Profiles:
    from dataclasses import replace

    return replace(composition, mono_sku_percentage=target)


@dataclass
class Outcome:
    """What one world gave: ``completed``, ``stood_still`` (W82's two rules), or a ``RunFailure`` kind with its shape
    (deadlocks: ``lane``, ``swap`` (W84), ``residual`` (W71's first residual) or ``other``) and diagnosis; the waits for
    a lane zone; the policies and the drawn values."""

    seed: int
    policies: dict[str, str]
    drawn: dict[str, Any]
    kind: str = "completed"
    shape: str | None = None
    diagnosis: str | None = None
    time: float = 0.0
    lane_waits: list[str] = field(default_factory=list)
    kpis: dict[str, float] = field(default_factory=dict)
    steps: int = 0

    @property
    def illegal(self) -> bool:
        """An outcome that fails the legality test and the benchmark's gate."""
        return self.kind in ("invalid_decision", "stalled") or self.shape == "lane" or bool(self.lane_waits)


def shape_of(diagnosis: Any) -> str:
    """The shape of a deadlock's diagnosis: ``lane`` when a lane zone is held or asked for (a defect of the row rule,
    P4-D16); ``swap`` when two vehicles stand on the two branches of one interface's base (W84); ``residual`` when the
    held nodes are two, each held by two vehicles that ask for the other (W71's first residual, W73); else ``other``."""
    held = {agv: tuple(resources) for agv, resources in diagnosis.held}
    requested = {agv: tuple(resources) for agv, resources in diagnosis.requested}
    named = [resource for resources in (*held.values(), *requested.values()) for resource in resources]
    if any(resource.startswith("lane:") for resource in named):
        return "lane"
    nodes = {agv: [r for r in resources if "~" not in r] for agv, resources in held.items()}
    bases = {node for found in nodes.values() for node in found if node.endswith((":base-", ":base+"))}
    if len(held) == 2 and len(bases) == 2 and len({node.split(":")[0] for node in bases}) == 1:
        return "swap"
    holders: dict[str, list[str]] = {}
    for agv, found in nodes.items():
        for node in found:
            holders.setdefault(node, []).append(agv)
    if len(holders) == 2 and all(len(agvs) == 2 for agvs in holders.values()):
        first, second = holders
        crossing = all((second if agv in holders[first] else first) in requested.get(agv, ()) for agv in held)
        if crossing:
            return "residual"
    return "other"


def _lane_wait(plant: Plant, event: TrafficWaitStarted, found: list[str]) -> None:
    """F-34: a wait whose resources include a lane zone that another vehicle holds at its start."""
    zones = {resource for resource in event.resources if resource.startswith("lane:")}
    if not zones:
        return
    ledger = plant.traffic_controller.ledger  # type: ignore[attr-defined]
    others = (agv for fleet in plant.fleets.values() for agv in fleet.vehicles if agv.id != event.agv)
    held = {resource.id for agv in others for resource in ledger.held(agv)}
    if zones & held:
        found.append(f"{float(event.t)}: {event.agv} on {event.node} waits for {sorted(zones & held)}")


def stood_still(kpis: dict[str, float], limit: float = LIMIT) -> bool:
    """The guide's two rules (W82): a stuck wait reported and a wait open at the end; or a wait open, or no mission
    concluded, for at least the last `limit` seconds."""
    open_wait = kpis.get("coordinator/traffic_wait_open_max", 0.0)
    stuck = any(value > 0 for name, value in kpis.items() if name.endswith("/stuck_waits"))
    if stuck and open_wait > 0:
        return True
    return open_wait >= limit or kpis.get("coordinator/time_since_last_mission", 0.0) >= limit


def run_world(seed: int, *, invariants: bool = True) -> Outcome:
    """Run the world of `seed` to its horizon, with ``PlantInvariants`` after every event unless `invariants` is
    false; a ``RunFailure`` is an outcome. Any other exception propagates."""
    drawn = world(seed)
    config = drawn.config
    env = plant_environment(config)
    controller = plant_controller(**drawn.policies)
    plant = build_plant(env, config, controller=controller, demand=builtin_demand())
    collectors = plant.attach_kpis()
    if invariants:
        PlantInvariants(plant)
    outcome = Outcome(seed, drawn.policies, drawn.drawn)
    if config.with_defaults().network.congestion:
        env.bus.subscribe(lambda event: _lane_wait(plant, event, outcome.lane_waits), (TrafficWaitStarted,))
    try:
        outcome.steps = checked_run(plant, steps=STEPS)()
    except RunFailure as failure:
        outcome.kind = failure.kind
        diagnosis = failure.diagnosis
        outcome.time = float(diagnosis.time)
        outcome.diagnosis = repr(diagnosis)
        if failure.kind == "deadlock":
            outcome.shape = shape_of(diagnosis)
        return outcome
    outcome.time = float(env.now)
    kpis = dict(collectors.plant.scalars())
    for traffic in collectors.traffic.values():
        kpis |= traffic.scalars()
    outcome.kpis = kpis
    if stood_still(kpis):
        outcome.kind = "stood_still"
    return outcome


@pytest.mark.timeout(180)  # measured: at most 29.5 s a world without coverage, four workers (Task 56)
@pytest.mark.parametrize("seed", SEEDS)
def test_reference_policies_never_decide_illegally(seed: int) -> None:
    """§15's legality argument, run (Task 56): the world of `seed`, with one registry name per slot, runs 4 simulated
    hours with ``PlantInvariants`` with no ``invalid_decision`` or ``stalled``, no wait for a lane zone and no deadlock
    naming a lane zone. A ``deadlock`` elsewhere and a ``battery_depleted`` are allowed (the benchmark counts them); the
    seed, the policies and the diagnosis are printed on failure."""
    outcome = run_world(seed)
    assert not outcome.illegal, (
        seed,
        outcome.policies,
        outcome.drawn,
        outcome.kind,
        outcome.diagnosis,
        outcome.lane_waits,
    )
    assert outcome.kind in ("completed", "stood_still", "deadlock", "battery_depleted"), outcome
    assert outcome.time > 0.0
