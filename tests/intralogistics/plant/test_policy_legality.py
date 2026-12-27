"""The legality of the reference policies: drawn worlds run with one registry name per slot, drawn uniformly, and no
decision of them is invalid.

A world (:func:`world`) draws its plant's network as ``test_generated_networks_are_sound`` draws it
(``test_network.random_config``); then, from a stream of its own, the vehicles (1 to 3 per fleet, both management modes
of A and B and of C), ``congestion``, a built-in demand (automatic profiles over 6 SKUs, ``Q`` from 1 to 33, the
mono-SKU target of :func:`_mono_target`, an exponential interarrival whose mean keeps the sizer's nominal fleet
utilisations below 0.7, ``k`` at least ``k_reference``), the battery (inactive, or active with ``E_max`` that covers the
horizon's travel at full speed) and the policies. It runs 4 simulated hours with ``PlantInvariants``
(:func:`run_world`).

An ``invalid_decision`` or a ``stalled`` fails the test, and so does a wait for a row (the reference policies keep one
active mission per row, so no vehicle of theirs waits for one; :func:`lane_wait`: a lane zone among the wait's
resources held by another vehicle, or in an earlier pending claim of one of its blockers) and a deadlock in which a
vehicle holds a lane zone. Only the worlds with ``congestion`` (a traffic controller that controls occupancy) can wait
or deadlock, so they alone are evidence of the row rule. A ``deadlock`` elsewhere (a limit of the network outside the
rows) and a ``battery_depleted`` (a threshold does not guarantee that a station is reached) are outcomes, counted by
``benchmarks/plant_policy_safety.py`` by shape and by traffic, charging and rest policy; a run that reaches its
horizon is a completed run, or one that stood still by this test's own rule (:func:`stood_still`, with its ``limit``
of 600 s).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import SimpleNamespace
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
from simulatte.intralogistics.plant.sizing import size
from tests.intralogistics.plant.support import PlantInvariants, checked_run
from tests.intralogistics.plant.test_network import random_config

SEEDS = range(9960000, 9960012)
"""The legality worlds of the suite, which draw every name of every slot. ``benchmarks/plant_policy_safety.py`` runs a
thousand others, from 9961000: run it after a change of a policy or of the decision round."""

HORIZON = 14400.0
"""Four simulated hours."""

STEPS = 5_000_000
"""The cap of SimPy steps of one world."""

LIMIT = 600.0
"""The ``limit`` of a standstill, 600 s, the value of ``docs/plant/how-to/detect-a-standstill.md``; not tied to a
horizon."""

UTILISATION = 0.7
"""The sizer's nominal utilisation of each fleet stays below this."""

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
    """A mono-SKU target that the calibration can reach for the constructed profiles of `config`: 100 % when ``Q`` is 1
    or every active profile has one SKU; else 45 % when it lies inside the interval of reachable shares, ``(sum_z w_z
    sum_s p_zs^Q, 1)``; else that interval's midpoint."""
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
    # the sizer's nominal utilisations at a provisional mean interarrival time; they scale with 1 / T
    provisional = config.with_overrides(
        {
            "demand.order_interarrival_time": Dist.exponential(1000),
            "demand.order_lead_time": Dist.constant(10**6),
            "production.k": 1,
        }
    )
    report = size(provisional)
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
    return replace(composition, mono_sku_percentage=target)


@dataclass
class Outcome:
    """What one world gave: ``completed``, ``stood_still`` (:func:`stood_still`), or a ``RunFailure`` kind with its
    shape (deadlocks: :func:`shape_of`) and diagnosis; the waits for a row (:func:`lane_wait`); the policies and the
    drawn values."""

    seed: int
    policies: dict[str, str]
    drawn: dict[str, Any]
    kind: str = "completed"
    shape: str | None = None
    diagnosis: str | None = None
    time: float = 0.0
    lane_waits: list[str] = field(default_factory=list)
    bundled_waits: int = 0
    leaving_waits: int = 0
    kpis: dict[str, float] = field(default_factory=dict)
    steps: int = 0

    @property
    def illegal(self) -> bool:
        """An outcome that fails the legality test and the benchmark's gate."""
        return self.kind in ("invalid_decision", "stalled") or self.shape == "lane" or bool(self.lane_waits)


def shape_of(diagnosis: Any) -> str:
    """The shape of a deadlock's diagnosis:

    - ``lane``: a vehicle of the cycle holds a lane zone (a defect of the row rule). A zone only asked for does not
      make the shape: a waiter whose claim names the row it enters next, free, is a ``residual`` when the nodes say
      so, and a wait for a row held by another vehicle is caught as a wait (:func:`lane_wait`), not by its shape;
    - ``swap``: two vehicles stand on the two branches of one interface's base (``test_swap.py``);
    - ``residual``: the held nodes are two, each held by two vehicles that ask for the other (four vehicles on two
      two-place backbone nodes);
    - ``aisle_crossing``: two vehicles, one holding a rack aisle's zone and asking for a node the other holds, the
      other asking for that aisle (for example a vehicle whose route crosses the aisle, on a rest move, given the
      pallet of the line node where a loaded vehicle waits for that aisle; a ``WaitOnly`` limit of aisles that routes
      cross, ``docs/plant/reference/known-limits.md``);
    - ``other``.
    """
    held = {agv: tuple(resources) for agv, resources in diagnosis.held}
    requested = {agv: tuple(resources) for agv, resources in diagnosis.requested}
    if any(resource.startswith("lane:") for resources in held.values() for resource in resources):
        return "lane"
    nodes = {
        agv: [r for r in resources if "~" not in r and not r.startswith("aisle:")] for agv, resources in held.items()
    }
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
    if len(held) == 2:
        (one, mine), (other, theirs) = held.items()
        for (a, a_held), (b, b_held) in (((one, mine), (other, theirs)), ((other, theirs), (one, mine))):
            aisles = {r for r in a_held if r.startswith("aisle:")}
            asked = set(requested.get(a, ()))
            if aisles & set(requested.get(b, ())) and asked & {r for r in b_held if "~" not in r}:
                return "aisle_crossing"
    return "other"


def _out_of(agv: Any, row: set[str]) -> bool:
    """Whether the front of `agv` is out of the row of node ids `row` and the vehicle is not entering it: it stands on
    a node that is not the row's, or moves towards one, and no node of its route ahead is the row's."""
    motion = agv.motion
    front = motion["to"] if motion is not None else (None if agv.current_node is None else agv.current_node.id)
    if front is None or front in row:
        return False
    route = agv.route
    nodes = [] if route is None else route["nodes"]
    ahead = nodes[nodes.index(front) + 1 :] if front in nodes else nodes
    return not row & set(ahead)


def lane_wait(plant: Plant, event: TrafficWaitStarted) -> str | None:
    """What a ``traffic.wait_started`` is with respect to the rows, read when it starts: None when its resources
    name no lane zone; ``held`` when another vehicle holds one of them (the reservation controller's ledger) and has
    its front in that row or is entering it; ``gated`` when one of its blockers has an earlier pending claim on one of
    them (the controller's gate: the blockers are the holders, then the vehicles whose earlier claims gate the wait);
    ``leaving`` when other vehicles hold them, each with its front out of that row already and not entering it (it
    stands on, or moves towards, a node that is not the row's: only its body holds the zone), and no blocker asked
    for them before; else ``bundled``, a wait for the junction leg that the zone is claimed with, the zone free and
    asked for by no one before. ``held`` and ``gated`` are waits for a row, which the
    reference policies never make; a ``bundled`` or ``leaving`` one is not: the policies see a row free once the
    vehicle that used it has left its access node, while a vehicle with a body holds the zone until its body has
    cleared that node."""
    zones = {resource for resource in event.resources if resource.startswith("lane:")}
    if not zones:
        return None
    controller = plant.traffic_controller
    ledger = controller.ledger  # type: ignore[attr-defined]
    vehicles = {agv.id: agv for fleet in plant.fleets.values() for agv in fleet.vehicles}
    holders = {
        agv_id: zones & {resource.id for resource in ledger.held(agv)}
        for agv_id, agv in vehicles.items()
        if agv_id != event.agv
    }
    holders = {agv_id: held for agv_id, held in holders.items() if held}
    if holders:
        rows = {lane.zone.id: {node.id for node in lane.nodes} for area in plant.areas for lane in area.lanes()}
        if not all(
            _out_of(vehicles[agv_id], set().union(*(rows[z] for z in held))) for agv_id, held in holders.items()
        ):
            return "held"
    pending = controller._pending  # type: ignore[attr-defined]  # the controller's pending claims, by vehicle
    for blocker in event.blockers:
        ahead = pending.get(vehicles.get(blocker))
        if ahead is not None and zones & {item.resource.id for item in ahead.request.claim.items}:
            return "gated"
    return "leaving" if holders else "bundled"


def _lane_wait(plant: Plant, event: TrafficWaitStarted, outcome: Outcome) -> None:
    """A wait for a row (:func:`lane_wait`, ``held`` or ``gated``) is recorded with its instant and vehicle; a
    ``bundled`` or ``leaving`` one is counted."""
    kind = lane_wait(plant, event)
    if kind in ("held", "gated"):
        zones = sorted(resource for resource in event.resources if resource.startswith("lane:"))
        outcome.lane_waits.append(
            f"{float(event.t)}: {event.agv}, before entering {event.node}, waits for {zones} ({kind})"
        )
    elif kind == "bundled":
        outcome.bundled_waits += 1
    elif kind == "leaving":
        outcome.leaving_waits += 1


def stood_still(kpis: dict[str, float], limit: float = LIMIT) -> bool:
    """This test's own rule of a standstill: a stuck wait reported and a wait open at the end; or a wait open, or no
    mission concluded, for at least the last `limit` seconds. The filter of
    ``docs/plant/how-to/detect-a-standstill.md`` reads the idle rule only while work is pending; this one does not, so
    it also counts a lull of the demand."""
    open_wait = kpis.get("coordinator/traffic_wait_open_max", 0.0)
    stuck = any(value > 0 for name, value in kpis.items() if name.endswith("/stuck_waits"))
    if stuck and open_wait > 0:
        return True
    return open_wait >= limit or kpis.get("coordinator/time_since_last_mission", 0.0) >= limit


def run_world(seed: int, *, invariants: bool = True, area_assignment: str | None = None) -> Outcome:
    """Run the world of `seed` to its horizon, with ``PlantInvariants`` after every event unless `invariants` is
    false; a ``RunFailure`` is an outcome. Any other exception propagates. With `area_assignment` that name replaces
    the drawn one, and every other draw stays (a choice among one or two names consumes the stream alike), so
    one seed can be run under each area assignment with everything else equal."""
    drawn = world(seed)
    if area_assignment is not None:
        drawn = replace(drawn, policies=drawn.policies | {"area_assignment": area_assignment})
    config = drawn.config
    env = plant_environment(config)
    controller = plant_controller(**drawn.policies)
    plant = build_plant(env, config, controller=controller, demand=builtin_demand())
    collectors = plant.attach_kpis()
    if invariants:
        PlantInvariants(plant)
    outcome = Outcome(seed, drawn.policies, drawn.drawn)
    if config.with_defaults().network.congestion:
        env.bus.subscribe(lambda event: _lane_wait(plant, event, outcome), (TrafficWaitStarted,))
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


@pytest.mark.timeout(180)  # measured: at most 29.5 s a world without coverage, four workers
@pytest.mark.parametrize("seed", SEEDS)
def test_reference_policies_never_decide_illegally(seed: int) -> None:
    """The world of `seed`, with one registry name per slot, runs 4 simulated
    hours with ``PlantInvariants`` with no ``invalid_decision`` or ``stalled``, no wait for a lane zone and no deadlock
    in which a vehicle holds a lane zone. A ``deadlock`` elsewhere and a ``battery_depleted`` are allowed (the
    benchmark counts them); the seed, the policies and the diagnosis are printed on failure."""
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


def test_every_registry_name_of_the_drawn_slots_is_drawn() -> None:
    """The worlds of :data:`SEEDS` draw every registry name of every slot they draw, so that each name
    decides in some world of the suite."""
    drawn = [world(seed).policies for seed in SEEDS]
    for slot in SLOTS_DRAWN:
        assert {policies[slot] for policies in drawn} == set(REFERENCE_POLICIES[slot]), slot


def diagnosis(held: dict[str, tuple[str, ...]], requested: dict[str, tuple[str, ...]]) -> SimpleNamespace:
    """A deadlock's diagnosis as ``shape_of`` reads it."""
    return SimpleNamespace(held=tuple(held.items()), requested=tuple(requested.items()))


@pytest.mark.parametrize(
    ("held", "requested", "shape"),
    [
        (  # a lane zone held: test_rows.py's dock deadlock without the row rule
            {"C-2": ("lane:SA1.0:2", "SA1.0:2.out"), "C-3": ("D1",)},
            {"C-2": ("C:5~SA1.0:2.out", "C:5", "C:5~D1", "D1"), "C-3": ("lane:SA1.0:2", "C:5~D1", "C:5")},
            "lane",
        ),
        (  # test_swap.py's minimal case
            {"B-1": ("B:base-",), "B-2": ("B:base+",)},
            {"B-1": ("B:0~B:base-", "B:0", "B:0~B:base+", "B:base+"), "B-2": ("B:0~B:base+", "B:0", "B:0~B:base-")},
            "swap",
        ),
        (  # the benchmark's world 9961527
            {"AB-1": ("B:5",), "AB-3": ("B:4",), "AB-4": ("B:5",), "AB-5": ("B:4",)},
            {
                "AB-1": ("B:4~B:5", "B:4"),
                "AB-3": ("aisle:W0", "B:4~B:5", "B:5"),
                "AB-4": ("B:4~B:5", "B:4"),
                "AB-5": ("aisle:W0", "B:4~B:5", "B:5"),
            },
            "residual",
        ),
        (  # the survey's sr04x-drawn, seed 7104: on backbone C, one waiter's claim names its next row, free
            {"C-1": ("C:19",), "C-2": ("C:19",), "C-3": ("C:18",), "C-4": ("C:18",)},
            {
                "C-1": ("C:18~C:19", "C:18", "C:18~D2", "D2"),
                "C-2": ("C:18~C:19", "C:18", "C:18~D2", "D2"),
                "C-3": ("lane:SA2.1:1", "C:18~C:19", "C:19"),
                "C-4": ("C:18~C:19", "C:19"),
            },
            "residual",
        ),
        (  # the benchmark's world 9961007
            {"AB-2": ("aisle:W2", "W2:in"), "AB-3": ("L1",)},
            {"AB-2": ("A:3~W2:in", "A:3", "A:3~L1", "L1"), "AB-3": ("aisle:W2", "A:3~L1", "A:3")},
            "aisle_crossing",
        ),
        (  # three vehicles in a ring of single nodes
            {"X-1": ("N1",), "X-2": ("N2",), "X-3": ("N3",)},
            {"X-1": ("N2",), "X-2": ("N3",), "X-3": ("N1",)},
            "other",
        ),
    ],
    ids=["lane", "swap", "residual", "residual_naming_a_row", "aisle_crossing", "other"],
)
def test_the_shapes_of_a_deadlock(held: dict[str, Any], requested: dict[str, Any], shape: str) -> None:
    """``shape_of`` names each shape from a small diagnosis: the first five from diagnoses that runs gave."""
    assert shape_of(diagnosis(held, requested)) == shape


class _Vehicle:
    def __init__(self, ident: str) -> None:
        self.id = ident
        self.motion: dict[str, str] | None = None
        self.current_node: SimpleNamespace | None = None
        self.route: dict[str, list[str]] | None = None

    def at(self, node: str | None = None, *, to: str | None = None, route: tuple[str, ...] = ()) -> None:
        """Stand on `node`, or move towards `to`, along `route` (node ids)."""
        self.current_node = None if node is None else SimpleNamespace(id=node)
        self.motion = None if to is None else {"to": to}
        self.route = {"nodes": list(route)} if route else None


class _Ledger:
    def __init__(self, held: dict[str, tuple[str, ...]]) -> None:
        self.by = held

    def held(self, agv: Any) -> tuple[SimpleNamespace, ...]:
        return tuple(SimpleNamespace(id=resource) for resource in self.by.get(agv.id, ()))


ROW_1 = ("SA0.0:1.in", "SA0.0:1.1", "SA0.0:1.2", "SA0.0:1.out")
"""The nodes of the fake plant's one row, whose lane zone is ``lane:SA0.0:1``; its junction on backbone C is ``C:1``."""


def _plant(
    held: dict[str, tuple[str, ...]],
    pending: dict[str, tuple[str, ...]],
    where: dict[str, dict[str, Any]] | None = None,
) -> Any:
    vehicles = {agv: _Vehicle(agv) for agv in ("C-1", "C-2", "C-3")}
    for agv, place in (where or {}).items():
        vehicles[agv].at(**place)
    claims = {
        vehicles[agv]: SimpleNamespace(
            request=SimpleNamespace(
                claim=SimpleNamespace(items=tuple(SimpleNamespace(resource=SimpleNamespace(id=r)) for r in items))
            )
        )
        for agv, items in pending.items()
    }
    controller = SimpleNamespace(ledger=_Ledger(held), _pending=claims)
    lane = SimpleNamespace(zone=SimpleNamespace(id="lane:SA0.0:1"), nodes=[SimpleNamespace(id=n) for n in ROW_1])
    return SimpleNamespace(
        traffic_controller=controller,
        fleets={"C": SimpleNamespace(vehicles=list(vehicles.values()))},
        areas=[SimpleNamespace(lanes=lambda: [lane])],
    )


def test_what_a_wait_naming_a_lane_zone_is() -> None:
    """``lane_wait``: None without a lane zone; ``held`` when another vehicle holds it; ``gated`` when a blocker has an
    earlier pending claim on it (a wait for the row as well); ``bundled`` when the zone is free and asked for by no one
    before (the wait is for the junction claimed with it)."""
    wait = TrafficWaitStarted(
        agv="C-3", node="C:1", resources=("lane:SA0.0:1", "C:0~C:1", "C:1"), blockers=("C-1", "C-2"), reason="occupied"
    )
    elsewhere = TrafficWaitStarted(agv="C-3", node="C:1", resources=("C:1",), blockers=("C-1",), reason="occupied")
    assert lane_wait(_plant({}, {}), elsewhere) is None
    assert lane_wait(_plant({"C-1": ("lane:SA0.0:1",)}, {}), wait) == "held"
    assert lane_wait(_plant({"C-3": ("lane:SA0.0:1",)}, {}), wait) == "bundled"  # its own holding does not count
    assert lane_wait(_plant({"C-1": ("C:1",)}, {"C-2": ("lane:SA0.0:1", "C:1")}), wait) == "gated"
    assert lane_wait(_plant({"C-1": ("C:1",)}, {"C-2": ("lane:SA0.0:3",)}), wait) == "bundled"


def test_a_wait_for_a_row_only_the_body_of_its_last_vehicle_holds() -> None:
    """``lane_wait`` tells a wait for the zone of a row whose holder has its front out of the row, and is not entering
    it, from a wait for a row: ``leaving`` when the holder stands on the junction ``C:1``, moves from the access node
    towards it or away along the backbone; ``held`` when it stands in the row, moves towards a node of the row, or
    stands outside with the row ahead on its route. With two holders, one in the row makes the wait ``held``."""
    wait = TrafficWaitStarted(
        agv="C-3", node="C:1", resources=("lane:SA0.0:1", "C:0~C:1", "C:1"), blockers=("C-1",), reason="occupied"
    )
    held = {"C-1": ("lane:SA0.0:1", "C:1")}
    leaving = [
        {"node": "C:1"},
        {"node": "SA0.0:1.out", "to": "C:1", "route": ("SA0.0:1.out", "C:1", "C:0")},
        {"node": "C:1", "to": "C:0", "route": ("SA0.0:1.out", "C:1", "C:0", "PC")},
    ]
    for place in leaving:
        assert lane_wait(_plant(held, {}, {"C-1": place}), wait) == "leaving", place
    inside = [
        {"node": "SA0.0:1.2"},
        {"node": "SA0.0:1.1", "to": "SA0.0:1.out", "route": ("SA0.0:1.1", "SA0.0:1.out", "C:1")},
        {"node": "C:1", "to": "SA0.0:1.out", "route": ("C:1", "SA0.0:1.out", "SA0.0:1.1")},
        {"node": "C:2", "to": "C:1", "route": ("C:2", "C:1", "SA0.0:1.out")},
        {"node": "C:1", "route": ("C:1", "SA0.0:1.out")},
    ]
    for place in inside:
        assert lane_wait(_plant(held, {}, {"C-1": place}), wait) == "held", place
    two = {"C-1": ("lane:SA0.0:1",), "C-2": ("lane:SA0.0:1",)}
    where = {"C-1": {"node": "C:1"}, "C-2": {"node": "SA0.0:1.2"}}
    assert lane_wait(_plant(two, {}, where), wait) == "held"
    # C-1 leaves the row, its body holds the zone, and C-2 asked for the zone before C-3: two vehicles were sent to
    # one row, a wait for the row
    gated = TrafficWaitStarted(
        agv="C-3", node="C:1", resources=("lane:SA0.0:1", "C:0~C:1", "C:1"), blockers=("C-1", "C-2"), reason="occupied"
    )
    leaving_body = {"C-1": {"node": "C:1", "to": "C:0", "route": ("C:1", "C:0")}}
    assert lane_wait(_plant(held, {"C-2": ("lane:SA0.0:1", "C:1")}, leaving_body), gated) == "gated"
    # C-2's earlier claim on another zone does not gate it
    assert lane_wait(_plant(held, {"C-2": ("lane:SA0.0:3",)}, leaving_body), gated) == "leaving"
