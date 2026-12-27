"""Test support of the plant package: the helpers the tests of the reference configurations share (a fixed demand, a
controller whose slots decide nothing, the plant's invariants), the small reference plant's sizing bases and the
truckload plant, whose counts the sizer computes.

The reference plants (``sr01_config`` to ``sr04_config``) and :class:`FixedComposer`, the composer of their ``fixed``
records, are the package's (``simulatte.intralogistics.plant``), re-exported here. ``SR01_POLICIES``,
``named_controller`` and ``AsFirstWorded`` live in ``named.py``, which an experiment's project can bundle, and are
re-exported here.

The reference configurations hold all their counts by hand, and none names a policy.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Any

import pytest

from simulatte.events import DomainEvent
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    AgvRouted,
    AgvStateChanged,
    MissionConcluded,
    MissionRevoked,
    MissionStarted,
    MissionStateChanged,
    PalletCreated,
    PalletRemoved,
    TrafficReleased,
    TrafficReserved,
    TrafficWaitStarted,
)
from simulatte.intralogistics.pallet import Position, create_pallet, live_pallets
from simulatte.intralogistics.plant.builder import Plant, build_plant, plant_environment
from simulatte.intralogistics.plant.config import (
    DemandConfig,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    Profiles,
    RunConfig,
    VehicleConfig,
    WarehouseConfig,
)
from simulatte.intralogistics.plant.control import AREA_ASSIGNMENT_TRIGGERS, AssignArea, PlantController
from simulatte.intralogistics.plant.demand import DemandContext, Order
from simulatte.intralogistics.plant.events import (
    AreaFreed,
    CommitmentMade,
    CommitmentReleased,
    OrderAssigned,
    TruckAdmitted,
)
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.plant.generator import demand_shares, prepare_demand
from simulatte.intralogistics.plant.scenarios import FixedComposer as FixedComposer
from simulatte.intralogistics.plant.scenarios import sr01_config as sr01_config
from simulatte.intralogistics.plant.scenarios import sr02_config as sr02_config
from simulatte.intralogistics.plant.scenarios import sr03a_config as sr03a_config
from simulatte.intralogistics.plant.scenarios import sr03b_config as sr03b_config
from simulatte.intralogistics.plant.scenarios import sr04_config as sr04_config
from simulatte.intralogistics.plant.sizing import size
from simulatte.intralogistics.routing import ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.pallet_support import MOVES_NO_PALLET, PalletInvariants
from tests.intralogistics.plant.named import SR01_POLICIES as SR01_POLICIES
from tests.intralogistics.plant.named import AsFirstWorded as AsFirstWorded
from tests.intralogistics.plant.named import named_controller as named_controller
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.traffic_support import FullReplay

if TYPE_CHECKING:
    from collections.abc import Iterator

    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.plant.view import PlantView


fixed_composer = FixedComposer.record
"""The custom composer record that always returns the given (SKU, quantity) pairs (``FixedComposer.record``)."""

POINT_VEHICLES: dict[str, Any] = {
    **{f"fleets.{f}.{name}": Decimal(0) for f in "ABC" for name in ("vehicle_length", "min_gap")},
    **{f"fleets.{f}.vehicle_width": None for f in "ABC"},
    "network.passing_speed": None,
}
"""The overrides that make the vehicles of a reference configuration points that pass at no cost: length and gap 0,
no width and no passing speed. A test of a mechanism that point vehicles show plainly (one lane, a hand-derived
time) applies them with ``config.with_overrides(POINT_VEHICLES)``."""


def sr01_sizing_base() -> PlantConfig:
    """The small reference plant (``sr01_config()``) with every count the sizer computes left out and ``k`` = 1200 s
    given, its nominal parameters (utilisations and availabilities 1, ``target_occupancy`` 0.8, ``aspect_ratio`` 0.5,
    ``search_radius`` 0) in place: the input of the sizing worked by hand in ``test_sizing.py``."""
    return sr01_config().with_overrides(
        {
            "production.N_lines": None,
            "docks.N_docks": None,
            "warehouse.N_x": None,
            "warehouse.N_y": None,
            "fleets.N_A": None,
            "fleets.N_B": None,
            "fleets.N_C": None,
            "network.parking_capacity.A": None,
            "network.parking_capacity.B": None,
            "network.parking_capacity.C": None,
        }
    )


def sr01_cycling_base() -> PlantConfig:
    """The sizing base of :func:`sr01_sizing_base` with ``Q`` 12, ``n_levels`` 4, ``k`` omitted and every count
    computed: the sizer's iteration of ``k`` (the warehouse depends on ``k`` and ``k`` on the warehouse) visits 86400,
    1702, 926, 1062 and comes back to 926, a cycle and not a fixed point."""
    return sr01_sizing_base().with_overrides({"demand.Q": 12, "warehouse.n_levels": 4, "production.k": None})


# ---------------------------------------------------------------------------------------------------------------------
# Demand


def orders_of(config: PlantConfig, *rows: tuple[float, Sequence[tuple[str, int]]]) -> list[Order]:
    """The orders of `rows`, each ``(issue, composition)``, numbered from 1 in row order, with the constant lead time,
    deviation and loading time allowance of `config` (1200 s, 0 s and 600 s in the small reference plant):
    ``appointment = issue + lead``, ``deadline = appointment + allowance``."""
    demand = config.with_defaults().demand
    lead, deviation = demand.order_lead_time, demand.arrival_deviation
    assert lead is not None and deviation is not None and demand.loading_time_allowance is not None
    assert lead.form == "constant" and deviation.form == "constant"
    allowance = float(demand.loading_time_allowance)
    found = []
    for sequence, (issue, composition) in enumerate(rows, start=1):
        appointment = issue + float(lead.mean)
        found.append(
            Order(
                sequence=sequence,
                issue=issue,
                composition=tuple(composition),
                appointment=appointment,
                deviation=float(deviation.mean),
                deadline=appointment + allowance,
            )
        )
    return found


SR01_ROWS = tuple((600.0 * n, (("S1", 4), ("S2", 2))) for n in range(1, 7))
"""The small reference plant's orders: issued every 600 s with the composition [(S1, 4), (S2, 2)]; the sixth, at
3600 s, is at the end of the run and is not issued."""


SR03A_ROWS = tuple((300.0 * n, (("S1", 4), ("S2", 2))) for n in range(1, 11))
"""A fixed demand for the transverse plant (``sr03a_config()``): ten orders issued every 300 s from 300 to 3000 s, each
with the small reference plant's composition, lead of 1200 s, allowance of 600 s and deviation 0 (with that plant's
spacing of 600 s only five orders would be issued before the horizon of 3600)."""


@dataclass
class FixedGenerator:
    """A generator that yields `orders` in turn, then None; `asks` counts its calls. It declares ``quantity`` only
    when one is given."""

    name: str
    orders: list[Order]
    asks: int = 0

    def next_order(self) -> Order | None:
        self.asks += 1
        index = self.asks - 1
        return self.orders[index] if index < len(self.orders) else None


@dataclass
class FixedDemand:
    """The factory of :func:`fixed_demand`: each call makes a new generator and keeps it (`generators`) with the
    context it received (`contexts`)."""

    orders: list[Order]
    name: str = "fixed"
    quantity: int | None = None
    generators: list[FixedGenerator] = field(default_factory=list)
    contexts: list[DemandContext] = field(default_factory=list)

    def __call__(self, context: DemandContext) -> FixedGenerator:
        generator = FixedGenerator(self.name, list(self.orders))
        if self.quantity is not None:
            generator.quantity = self.quantity  # type: ignore[attr-defined]
        self.contexts.append(context)
        self.generators.append(generator)
        return generator


def fixed_demand(orders: Iterable[Order], name: str = "fixed", *, quantity: int | None = None) -> FixedDemand:
    """A demand factory whose generator, named `name`, yields `orders` in turn, then None; with `quantity` the
    generator declares the size of every order, which the plant then checks each order against."""
    return FixedDemand(list(orders), name, quantity)


# The drawn values the plant tests pin (the orders of DrawnDemand below and of the built-in generator, for the seeds of
# the configurations here and the tests' SEED constants) were measured on macOS and pass on Linux, where CI runs, by the
# seeds chosen: a seed's demand can differ between macOS and Linux, whose maths libraries differ in the last place of
# `math.log` for a few arguments, and one such difference changes every later draw of its stream. A seed pinned anew is
# checked on both. See the warning under "The built-in generator" in docs/plant/reference/demand.md.
def _drawn(law: Dist, stream: random.Random) -> float:
    """A value of `law`: its value when constant, with no draw; an exponential by ``expovariate`` and a uniform by
    ``uniform`` from `stream`."""
    if law.form == "constant":
        return float(law.mean)
    if law.form == "uniform":
        return stream.uniform(float(exact(law.params["min"])), float(exact(law.params["max"])))
    assert law.form == "exponential", f"DrawnDemand draws constant, uniform and exponential laws only, not {law.form}"
    return stream.expovariate(1 / float(law.mean))


@dataclass
class DrawnGenerator:
    """The generator of :class:`DrawnDemand`: each order is issued an interarrival after the previous one (from 0),
    drawn from ``demand.interarrival``; its appointment is a lead time later (``demand.lead_time``; the float sum), its
    deviation is drawn from ``demand.deviation`` and its deadline is ``loading_time_allowance`` after the appointment;
    its composition is ``randint(0, Q)`` pallets of the first SKU drawn from ``demand.composition`` and the rest of
    ``Q`` of the second, a SKU with no pallet left out. A constant law draws nothing. It declares ``quantity = Q``."""

    name: str
    context: DemandContext
    issue: float = 0.0
    sequence: int = 0

    @property
    def quantity(self) -> int:
        return self.context.Q

    def next_order(self) -> Order:
        context, demand = self.context, self.context.config
        assert demand.order_interarrival_time is not None and demand.order_lead_time is not None
        assert demand.arrival_deviation is not None and demand.loading_time_allowance is not None
        self.issue += _drawn(demand.order_interarrival_time, context.stream("interarrival"))
        lead = _drawn(demand.order_lead_time, context.stream("lead_time"))
        appointment = self.issue + lead
        deviation = _drawn(demand.arrival_deviation, context.stream("deviation"))
        first = context.stream("composition").randint(0, context.Q)
        pairs = ((context.skus[0], first), (context.skus[1], context.Q - first))
        self.sequence += 1
        return Order(
            sequence=self.sequence,
            issue=self.issue,
            composition=tuple(pair for pair in pairs if pair[1] > 0),
            appointment=appointment,
            deviation=deviation,
            deadline=appointment + float(exact(demand.loading_time_allowance)),
        )


@dataclass
class DrawnDemand:
    """A small drawn demand for tests, not the built-in generator: a factory whose generators draw
    from the context's ``demand.*`` streams only (:class:`DrawnGenerator`); `calls` counts the factory's calls."""

    name: str = "drawn"
    calls: int = 0

    def __call__(self, context: DemandContext) -> DrawnGenerator:
        self.calls += 1
        return DrawnGenerator(self.name, context)


# ---------------------------------------------------------------------------------------------------------------------
# Controllers


class IdleSlot:
    """A barrier slot that listens to nothing and decides nothing."""

    listens: frozenset[StrEnum] = frozenset()

    def decide(self, view: Any) -> None:
        return None


class IdleHelper:
    """A helper slot that proposes nothing."""

    def choose(self, view: Any, *args: Any) -> tuple[()]:
        return ()


def idle_controller(**slots: Any) -> PlantController:
    """A :class:`PlantController` whose every slot is filled with one that decides nothing (traffic ``WaitOnly``,
    routing ``ShortestDistanceRouter``); `slots` replace them, None leaving a slot out."""
    filled: dict[str, Any] = {
        "area_assignment": IdleSlot(),
        "storage": IdleHelper(),
        "retrieval": IdleHelper(),
        "missions_ab": IdleSlot(),
        "missions_c": IdleSlot(),
        "rest": IdleSlot(),
        "charging": IdleSlot(),
        "traffic": WaitOnly(),
        "routing": ShortestDistanceRouter(),
    }
    filled.update(slots)
    return PlantController(**filled)


# ---------------------------------------------------------------------------------------------------------------------
# Plants with timed orders (the trucks' tests)


def timed_order(
    sequence: int, issue: float, composition: Sequence[tuple[str, int]], *, arrival: float | None = None
) -> Order:
    """An order with the small reference plant's times (lead 1200 s, allowance 600 s) whose truck arrives at `arrival`
    (its appointment by default)."""
    appointment = issue + 1200.0
    arrival = appointment if arrival is None else arrival
    return Order(
        sequence=sequence,
        issue=issue,
        composition=tuple(composition),
        appointment=appointment,
        deviation=arrival - appointment,
        deadline=appointment + 600.0,
    )


def plant_with(config: PlantConfig, orders: Sequence[Order] = (), *, replay: bool = False, **slots: Any) -> Plant:
    """The plant of `config` with ``test_controller`` (`slots` replacing its slots) and the fixed demand `orders`; with
    `replay`, a ``FullReplay`` checks every event from the first on."""
    env = plant_environment(config)
    if replay:
        FullReplay(env)
    return build_plant(env, config, controller=test_controller(config, **slots), demand=fixed_demand(list(orders)))


def recorded(plant: Plant, *kinds: type[DomainEvent]) -> list[Any]:
    """A list that receives every event of `kinds` the plant's environment emits."""
    found: list[Any] = []
    plant.env.bus.subscribe(found.append, kinds)
    return found


def order_by_id(plant: Plant, order_id: str) -> ShippingOrder:
    return next(order for order in plant.orders() if order.id == order_id)


def stock(plant: Plant, count: int, sku: str = "S1") -> list[Pallet]:
    """`count` pallets of `sku` in the slots of rack 0 at level 0, by span, then place, then side."""
    rack = plant.racks[0]
    slots = [rack.slot(span, place, side, 0) for span in range(2) for place in range(3) for side in ("left", "right")]
    return [create_pallet(slot, plant.coordinator.skus[sku]) for slot in slots[:count]]


class Scripted:
    """A barrier slot that listens to `listens`, records each ask (time and raised pairs) and answers the next of
    `answers` (each a function of the view), then None."""

    def __init__(self, listens: frozenset[StrEnum], *answers: Callable[[PlantView], Any]) -> None:
        self.listens = listens
        self.answers = list(answers)
        self.asked: list[tuple[float, tuple[tuple[StrEnum, object | None], ...]]] = []

    def decide(self, view: PlantView) -> Any:
        self.asked.append((view.now, view.raised()))
        return self.answers.pop(0)(view) if self.answers else None


class Assigning:
    """An area slot that, once `ready(view)` holds, answers ``AssignArea`` for each `(order id, area index)` of `pairs`
    in turn, one per answer, then None."""

    listens: frozenset[StrEnum] = AREA_ASSIGNMENT_TRIGGERS

    def __init__(
        self, plant: Callable[[], Plant], pairs: Sequence[tuple[str, int]], ready: Callable[[PlantView], bool]
    ) -> None:
        self.plant = plant
        self.pairs = list(pairs)
        self.ready = ready

    def decide(self, view: PlantView) -> AssignArea | None:
        if not self.pairs or not self.ready(view):
            return None
        order_id, area = self.pairs.pop(0)
        plant = self.plant()
        return AssignArea(order_by_id(plant, order_id), plant.areas[area])


# ---------------------------------------------------------------------------------------------------------------------
# The truckload plant


def truckload_config(hours: int = 2, energy: EnergyConfig = EnergyConfig(battery="inactive")) -> PlantConfig:
    """The truckload plant: orders of a truckload (33 pallets over 12 SKUs, automatic profiles) about every 15 minutes,
    due 40 minutes after their issue, with `energy`; the sizer computes the counts and ``k`` (1660 s; 96 rack slots, two
    docks of two areas, ``N_B`` 3). `hours` of observation, no warm-up, seed 42."""
    vehicle = {
        "v_loaded": 1,
        "v_unloaded": 1,
        "acceleration": 0.5,
        "deceleration": 0.5,
        "t_pickup_base": 4,
        "t_dropoff_base": 4,
        "vehicle_length": 0,
        "min_gap": 0,
    }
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
        energy=energy,
        run=RunConfig(warm_up=0, observation_duration=hours * 3600, seed=42),
    )
    config = prepare_demand(config).config
    report = size(config, pallet_shares=demand_shares(config))
    assert report.ok and report.config is not None, report.errors
    return report.config


# ---------------------------------------------------------------------------------------------------------------------
# Invariants


@dataclass(frozen=True)
class _Row:
    """A staging row by ids: its zone, its nodes (start access, positions, end access) and its two junctions."""

    zone: str
    nodes: tuple[str, ...]
    junctions: tuple[str, str]


class PlantInvariants:
    """The plant's invariants, checked after every domain event (``checked`` counts them); a violation raises
    ``AssertionError`` out of the emitting call, so out of ``env.run()``. Conservation, docks and commitment are not
    checked again after an event that moves no pallet (``MOVES_NO_PALLET``).

    - The generic layer's :class:`PalletInvariants` (subscribed alongside).
    - The state durations of every vehicle sum to the time observed, and agree with those accounted from the
      ``agv.state_changed`` events.
    - Conservation, per SKU: the pallets created equal those on the stands, in the racks, on the vehicles, in the
      staging areas and in the trucks at the docks, plus those removed with departed trucks.
    - Docks: at most one truck at each dock, and every pallet in a truck the plant admitted is committed to that
      truck's order (from the ``truck.admitted`` and ``commitment.*`` events).
    - Commitment, from the ``commitment.*`` events: a pallet is committed to one order at a time; for every order and
      SKU of its composition the pallets committed to it are ``order.committed(sku)``, and ``residual`` is
      ``requested - committed``, never negative; every committed pallet's SKU is in its order's composition; a pallet
      is committed by its B mission, whose exit reservation it carries at the ``commitment.made``; each committed
      pallet is in exactly one of its states: in a rack slot, on a vehicle, in staging, in a truck, or delivered
      (removed with its truck, which conservation checks), and the coordinator names its order.
    - Areas, from the ``order.assigned`` and ``area.freed`` events: an order is assigned at most once, and an area
      holds at most one order, from its assignment to the ``area.freed`` of that order, after which it may hold a
      later one.
    - Under ``congestion`` (`lanes`, by default the configuration's), the lane checks of ``LaneMonitor``
      (``tests/intralogistics/lane_worlds.py``), by the same checks: at most one vehicle on the nodes of each row
      (standing on one, or moving onto one); a vehicle enters a position holding a pallet only to pick it up
      (unloaded, its mission's origin that position); no ``traffic.wait_started`` of a vehicle standing on a row's
      access node or junction whose resources include that row's zone (a wait there for the two-place connector
      alone, whose claim does not carry the row's zone, is not one); a vehicle leaves a row by the access node it
      entered by. Vehicles are located from the ``agv.move_*`` events.
    - Under ``congestion`` too, a rack aisle admits one vehicle: at most one vehicle on the nodes of each aisle zone
      (standing on one, or moving onto one), by the same location as the rows'.
    """

    def __init__(self, plant: Plant, *, lanes: bool | None = None) -> None:
        self.plant = plant
        env = self.env = plant.env
        self.lanes = bool(plant.config.with_defaults().network.congestion) if lanes is None else lanes
        self.checked = 0
        self.vehicles: dict[str, AGV] = {agv.id: agv for fleet in plant.fleets.values() for agv in fleet.vehicles}
        self.created: Counter[str] = Counter(pallet.sku.id for pallet in live_pallets(env))
        self.departed: Counter[str] = Counter()
        self.sku_of: dict[str, str] = {pallet.id: pallet.sku.id for pallet in live_pallets(env)}
        self.states: dict[str, tuple[str, float]] = {
            agv_id: (agv.state.name, float(env.now)) for agv_id, agv in self.vehicles.items()
        }
        self.durations: dict[str, Counter[str]] = {
            agv_id: Counter({state.name: duration for state, duration in agv._durations_now().items()})
            for agv_id, agv in self.vehicles.items()
        }
        self.rows: list[_Row] | None = None  # resolved after activation
        self.at: dict[str, str | None] = {}
        self.moving: dict[str, tuple[str, str]] = {}
        self.entered: dict[str, tuple[int, str]] = {}
        self.committed: dict[str, str] = {}  # pallet id -> order id
        self.assigned: Counter[str] = Counter()  # order id -> assignments
        self.holding: dict[str, str] = {}  # area id -> order id
        self.truck_order: dict[str, str] = {}  # truck id -> order id
        self.pallets = PalletInvariants(env)
        env.bus.subscribe(self, "*")

    # Lanes, by ids

    def _resolve(self) -> None:
        rows = []
        for area in self.plant.areas:
            for lane in area.lanes():
                rows.append(
                    _Row(lane.zone.id, tuple(node.id for node in lane.nodes), tuple(n.id for n in lane.junctions))
                )
        self.rows = rows
        self.row_of = {node: index for index, row in enumerate(rows) for node in row.nodes}
        self.zone_row = {row.zone: index for index, row in enumerate(rows)}
        self.gates: dict[str, set[int]] = {}
        self.access_of: dict[str, list[tuple[int, str]]] = {}
        for index, row in enumerate(rows):
            for node in (row.nodes[0], row.nodes[-1], *row.junctions):
                self.gates.setdefault(node, set()).add(index)
            self.access_of.setdefault(row.junctions[0], []).append((index, row.nodes[0]))
            self.access_of.setdefault(row.junctions[1], []).append((index, row.nodes[-1]))
        network = self.plant.network
        self.aisle_of: dict[str, str] = {
            member: zone_id
            for zone_id in network.aisle_zones
            for member in network.zones[zone_id]["members"]
            if isinstance(member, str)
        }
        self.position_at: dict[str, Position] = {
            position.node.id: position for area in self.plant.areas for position in area.positions
        }
        for agv_id, agv in self.vehicles.items():
            node = agv.current_node
            self.at[agv_id] = None if node is None else node.id

    # The checks

    def __call__(self, event: DomainEvent) -> None:
        env = self.env
        now = float(env.now)
        if isinstance(event, PalletCreated):
            self.created[event.sku] += 1
            self.sku_of[event.pallet] = event.sku
        elif isinstance(event, PalletRemoved):
            assert env.entities.kind_of(event.holder) == "truck", ("conservation: a pallet left the plant", event)
            self.departed[self.sku_of[event.pallet]] += 1
        elif isinstance(event, CommitmentMade):
            assert event.pallet not in self.committed, ("commitment: a pallet committed twice", event)
            self.committed[event.pallet] = event.order
            pallet = next(p for p in live_pallets(env) if p.id == event.pallet)
            taker = pallet.holder.exit_reserved_by if isinstance(pallet.holder, Position) else None
            assert taker is not None and taker.id == event.mission, ("commitment: committed by no B mission", event)
        elif isinstance(event, CommitmentReleased):
            assert self.committed.pop(event.pallet, None) == event.order, (
                "commitment: a release of no commitment",
                event,
            )
        elif isinstance(event, OrderAssigned):
            self.assigned[event.order] += 1
            assert self.assigned[event.order] == 1, ("areas: an order assigned twice", event)
            assert event.area not in self.holding, ("areas: an area holds two orders", event, self.holding)
            self.holding[event.area] = event.order
        elif isinstance(event, AreaFreed):
            assert self.holding.pop(event.area, None) == event.order, (
                "areas: freed an area its order does not hold",  # test_trucks.py matches the text
                event,
            )
        elif isinstance(event, TruckAdmitted):
            assert event.truck not in self.truck_order, ("docks: a truck admitted twice", event)
            self.truck_order[event.truck] = event.order
        elif isinstance(event, AgvStateChanged) and event.agv in self.vehicles:
            state, since = self.states[event.agv]
            assert event.previous == state, (
                "state durations: the previous state differs",
                event.agv,
                event.previous,
                state,
            )
            self.durations[event.agv][state] += now - since
            self.states[event.agv] = (event.state, now)
        if self.lanes and env.activated:
            if self.rows is None:
                self._resolve()
            self._lanes(event)
        self._durations(now)
        if not event.type_name.startswith(MOVES_NO_PALLET):
            self._conservation()
            self._docks()
            self._commitment()
        self.checked += 1

    def _durations(self, now: float) -> None:
        for agv_id, agv in self.vehicles.items():
            durations = agv._durations_now()
            assert _close(math.fsum(durations.values()), now), ("state durations: the sum", agv_id, durations, now)
            state, since = self.states[agv_id]
            own = Counter(self.durations[agv_id])
            own[state] += now - since
            for kind, value in durations.items():
                assert _close(value, own[kind.name]), ("state durations", agv_id, kind.name, value, own[kind.name])

    def _conservation(self) -> None:
        held: Counter[str] = Counter()
        plant = self.plant
        trucks = [dock.truck for dock in plant.docks if dock.truck is not None]
        for holder in (*plant.stands, *plant.racks, *plant.areas, *trucks):
            held.update(position.pallet.sku.id for position in holder.positions if position.pallet is not None)
        held.update(agv.pallet.sku.id for agv in self.vehicles.values() if agv.pallet is not None)
        assert +(held + self.departed) == +self.created, (
            "conservation",
            dict(held),
            dict(self.departed),
            dict(self.created),
        )

    def _commitment(self) -> None:
        coordinator = self.plant.coordinator
        live: dict[str, Pallet] = {pallet.id: pallet for pallet in live_pallets(self.env)}
        racks, areas = self.plant.racks, self.plant.areas
        counted = Counter((order_id, self.sku_of[pallet_id]) for pallet_id, order_id in self.committed.items())
        for order in coordinator.orders():
            for sku, requested in order.composition:
                mine = counted[(order.id, sku.id)]
                assert mine == order.committed(sku), ("commitment: committed", order.id, sku.id, mine)
                assert order.residual(sku) == requested - mine >= 0, ("commitment: residual", order.id, sku.id)
        orders = {order.id: order for order in coordinator.orders()}
        for pallet_id, order_id in self.committed.items():
            requested = {sku.id for sku, _ in orders[order_id].composition}
            assert self.sku_of[pallet_id] in requested, (
                "commitment: a pallet of a SKU its order does not hold",
                pallet_id,
            )
            pallet = live.get(pallet_id)
            if pallet is None:
                continue  # delivered: removed with its truck (conservation allows no other removal)
            found = coordinator.commitment(pallet)
            assert found is not None and found.id == order_id, ("commitment: the coordinator's commitment", pallet_id)
            holder = pallet.holder
            if isinstance(holder, AGV):
                continue  # on board, towards staging or the truck
            assert isinstance(holder, Position), ("commitment: a committed pallet nowhere", pallet_id, holder)
            if not any(holder.holder is rack for rack in racks):
                kind = getattr(holder.holder, "kind", None)
                assert any(holder.holder is area for area in areas) or kind == "truck", (
                    "commitment: a committed pallet outside its states",
                    pallet_id,
                    holder.id,
                )

    def _docks(self) -> None:
        live = self.env.entities.live()
        for dock in self.plant.docks:
            at_dock = [entity for entity in live if entity.kind == "truck" and getattr(entity, "dock", None) is dock]
            assert len(at_dock) <= 1, ("docks: two trucks at one dock", dock.id, [truck.id for truck in at_dock])
            assert dock.truck is None or dock.truck in at_dock, (dock.id, dock.truck, at_dock)
            truck = dock.truck
            order = None if truck is None else self.truck_order.get(truck.id)
            if truck is None or order is None:
                continue
            for position in truck.positions:
                pallet = position.pallet
                if pallet is not None:
                    assert self.committed.get(pallet.id) == order, (
                        "trucks: a pallet of another order",  # test_trucks.py matches the text
                        truck.id,
                        pallet.id,
                    )

    def _lanes(self, event: DomainEvent) -> None:
        if isinstance(event, AgvMoveStarted) and event.agv in self.vehicles:
            self._entering(event.agv, event.to_node)
            self.moving[event.agv] = (event.from_node, event.to_node)
        elif isinstance(event, AgvMoveEnded) and event.agv in self.vehicles:
            move = self.moving.pop(event.agv, None)
            self.at[event.agv] = event.node
            if move is not None and event.node == move[1]:
                self._arrived(event.agv, *move)
        elif isinstance(event, TrafficWaitStarted) and event.agv in self.vehicles:
            self._waiting(event.agv, event.resources)
        self._occupancy()

    def _entering(self, agv_id: str, node: str) -> None:
        position = self.position_at.get(node)
        if position is None or position.pallet is None:
            return
        agv = self.vehicles[agv_id]
        mission = agv.mission
        assert agv.pallet is None and mission is not None and mission.origin is position, (
            "LANE entered a position holding a pallet, not to pick it up",
            agv_id,
            position.id,
        )

    def _arrived(self, agv_id: str, source: str, target: str) -> None:
        if target in self.row_of and source not in self.row_of:  # into a row from its junction
            self.entered[agv_id] = (self.row_of[target], target)
        elif target in self.access_of and source in self.row_of:  # out of a row onto a junction
            for row, access in self.access_of[target]:
                if source == access:
                    assert self.entered.pop(agv_id, None) == (row, access), (
                        "LANE left a row by the other access node",
                        agv_id,
                        access,
                    )

    def _waiting(self, agv_id: str, resources: Sequence[str]) -> None:
        at = self.at.get(agv_id)
        for zone in resources:
            row = self.zone_row.get(zone)
            if row is None:
                continue
            assert at is not None, ("LANE waited for a row standing on no node", agv_id, zone)
            assert row not in self.gates.get(at, ()), (
                "LANE waited for a row on its access node or junction",
                agv_id,
                at,
            )

    def _occupancy(self) -> None:
        assert self.rows is not None
        inside: dict[int, list[str]] = {}
        in_aisle: dict[str, list[str]] = {}
        for agv_id in self.vehicles:
            move = self.moving.get(agv_id)
            node = move[1] if move is not None else self.at.get(agv_id)
            if node is None:
                continue
            row = self.row_of.get(node)
            if row is not None:
                inside.setdefault(row, []).append(agv_id)
            aisle = self.aisle_of.get(node)
            if aisle is not None:
                in_aisle.setdefault(aisle, []).append(agv_id)
        for row, who in inside.items():
            assert len(who) <= 1, ("LANE two vehicles on a row's nodes", self.rows[row].zone, sorted(who))
        for aisle, who in in_aisle.items():
            assert len(who) <= 1, ("AISLE two vehicles in an aisle zone", aisle, sorted(who))


class LaneCounts:
    """Counts, from a run's events, of what the lane and aisle rules govern (the measures of ``LaneMonitor`` in
    ``tests/intralogistics/lane_worlds.py``, read the same way), for the vehicles `vehicles` of `env`; `rows` gives,
    once the environment is activated, the zone id of every row node by node id, and `aisles` the ids of the aisle zones
    (:meth:`of` fills the three from a plant):

    - `row_waits`: ``traffic.wait_started`` whose resources include a row's zone that another vehicle holds (a claim
      onto a junction always carries the row's zone, so a wait counts only when the zone is held); holdings from
      ``traffic.reserved`` and ``traffic.released``;
    - `held`: episodes in which a vehicle with no mission in progress (from ``mission.started`` to its conclusion,
      revocation or give-up) is on a row's nodes (standing on one, or moving onto one, as ``PlantInvariants`` locates
      it) while time advances, as ``(vehicle, zone, since, duration)``: an episode that ends at the instant it began
      (a mission concluded in a row and the next one started at that instant) is not one; :meth:`summary` counts those
      longer than ``HELD_BOUND``;
    - `returned`: by purpose, the rest and make-way moves (from their ``agv.routed``) that ended (the vehicle idle)
      without leaving the node they started from, as ``View.move_returned`` names them; `cut_short`: those that a
      mission or another move ended before the vehicle left that node; :meth:`close` reports the moves still under way
      at the end of the run, by purpose, in `open` and, those whose vehicle has not left its first node, in
      `open_at_start`;
    - `aisle_waits`: ``traffic.wait_started`` whose resources include an aisle zone, as the aisle gates count them, and
      `aisle_waits_held`: those whose aisle zone another vehicle holds.
    """

    def __init__(
        self,
        env: Environment,
        vehicles: Iterable[str],
        rows: Callable[[], dict[str, str]] = dict,
        aisles: Iterable[str] = (),
    ) -> None:
        self.env = env
        self.vehicles = sorted(vehicles)
        self.rows = rows
        self.aisles = frozenset(aisles)
        self.lanes: dict[str, str] | None = None  # row node id -> the row's zone id, after activation
        self.holders: dict[str, set[str]] = {}
        self.node: dict[str, str] = {}
        self.mission: dict[str, str | None] = {}
        self.moves: dict[str, tuple[str, str]] = {}  # vehicle -> purpose, first node
        self.left: set[str] = set()
        self.episodes: dict[str, tuple[str, float]] = {}
        self.held: list[tuple[str, str, float, float]] = []
        self.returned: Counter[str] = Counter()
        self.cut_short: Counter[str] = Counter()
        self.open: Counter[str] = Counter()
        self.open_at_start: Counter[str] = Counter()
        self.waits = self.row_waits = self.aisle_waits = self.aisle_waits_held = 0
        env.bus.subscribe(self, "*")

    @classmethod
    def of(cls, plant: Plant) -> LaneCounts:
        """The counts of `plant`: its vehicles, the rows of its staging areas and its aisle zones."""

        def rows() -> dict[str, str]:
            return {node.id: lane.zone.id for area in plant.areas for lane in area.lanes() for node in lane.nodes}

        vehicles = [agv.id for fleet in plant.fleets.values() for agv in fleet.vehicles]
        return cls(plant.env, vehicles, rows, plant.network.aisle_zones)

    def _held_by_another(self, resource: str, agv: str) -> bool:
        return bool(self.holders.get(resource, set()) - {agv})

    def _end_move(self, agv: str, *, ended: bool) -> None:
        move = self.moves.pop(agv, None)
        if move is not None and agv not in self.left:
            (self.returned if ended else self.cut_short)[move[0]] += 1
        self.left.discard(agv)

    def __call__(self, event: DomainEvent) -> None:
        if self.lanes is None and self.env.activated:
            self.lanes = self.rows()
        if isinstance(event, TrafficReserved):
            for resource in event.resources:
                self.holders.setdefault(resource, set()).add(event.agv)
        elif isinstance(event, TrafficReleased):
            for resource in event.resources:
                self.holders.get(resource, set()).discard(event.agv)
        elif isinstance(event, TrafficWaitStarted):
            self.waits += 1
            zones = set((self.lanes or {}).values())
            if any(r in zones and self._held_by_another(r, event.agv) for r in event.resources):
                self.row_waits += 1
            aisles = [r for r in event.resources if r in self.aisles]
            self.aisle_waits += bool(aisles)
            self.aisle_waits_held += any(self._held_by_another(r, event.agv) for r in aisles)
        elif isinstance(event, AgvMoveStarted):
            self.node[event.agv] = event.to_node
        elif isinstance(event, AgvMoveEnded):
            self.node[event.agv] = event.node
            move = self.moves.get(event.agv)
            if move is not None and event.node != move[1]:
                self.left.add(event.agv)
        elif isinstance(event, MissionStarted):
            self.mission[event.agv] = event.mission
            self._end_move(event.agv, ended=False)
        elif isinstance(event, MissionConcluded | MissionRevoked) or (
            isinstance(event, MissionStateChanged) and event.reason == "gave_up"
        ):
            if self.mission.get(event.agv) == event.mission:  # a revoked mission may be one still queued
                self.mission[event.agv] = None
        elif isinstance(event, AgvRouted) and event.reason in ("rest", "make_way", "charging"):
            self._end_move(event.agv, ended=False)
            if event.reason != "charging":
                self.moves[event.agv] = (event.reason, event.origin)
        elif isinstance(event, AgvStateChanged) and event.state == "IDLE" and event.agv in self.moves:
            self._end_move(event.agv, ended=True)
        if self.lanes is not None:
            self._episodes(float(event.t))

    def _end_episode(self, agv: str, t: float) -> None:
        zone, since = self.episodes.pop(agv)
        if t > since:  # time advanced while the vehicle held the row without a mission
            self.held.append((agv, zone, since, t - since))

    def _episodes(self, t: float) -> None:
        assert self.lanes is not None
        for agv in self.vehicles:
            node = self.node.get(agv)
            zone = None if node is None or self.mission.get(agv) is not None else self.lanes.get(node)
            episode = self.episodes.get(agv)
            if episode is not None and episode[0] != zone:
                self._end_episode(agv, t)
                episode = None
            if zone is not None and episode is None:
                self.episodes[agv] = (zone, t)

    def close(self, t: float) -> None:
        """End the run at `t`: close the open episodes, and report the moves still under way (`open`,
        `open_at_start`)."""
        for agv in sorted(self.episodes):
            self._end_episode(agv, t)
        for agv, (purpose, _) in sorted(self.moves.items()):
            self.open[purpose] += 1
            if agv not in self.left:
                self.open_at_start[purpose] += 1

    def summary(self) -> dict[str, Any]:
        """The counts as a dictionary (after :meth:`close`)."""
        from tests.intralogistics.lane_worlds import HELD_BOUND

        return {
            "row_waits": self.row_waits,
            "held": len(self.held),
            "held_over_bound": sum(1 for *_, duration in self.held if duration > HELD_BOUND),
            "longest_hold": round(max((duration for *_, duration in self.held), default=0.0), 6),
            "returned": dict(self.returned),
            "cut_short": dict(self.cut_short),
            "open": dict(self.open),
            "open_at_start": dict(self.open_at_start),
            "aisle_waits": self.aisle_waits,
            "aisle_waits_held": self.aisle_waits_held,
            "waits": self.waits,
        }


def _close(value: float, expected: float) -> bool:
    """Whether `value` is within 1e-9 of `expected`: ``pytest.approx(expected, abs=1e-9)``, which with no ``rel`` checks
    the absolute difference only, without building an object at each of the many comparisons."""
    return abs(value - expected) <= 1e-9


def checked_run(plant: Plant, *, steps: int, until: float | None = None) -> Callable[[], int]:
    """Activate the plant's environment, bound it to `steps` SimPy steps (``StepLimit`` past them) and return a call
    that runs it to `until` (by default its horizon) and returns the steps taken."""
    from tests.intralogistics.lane_worlds import bounded

    env = plant.env
    env.activate()
    counted = bounded(env, steps)

    def run() -> int:
        if until is None:
            plant.run()
        else:
            env.run(until=until)
        return counted[0]

    return run


# ---------------------------------------------------------------------------------------------------------------------
# Small helpers of the scenario tests


def approx(value: float) -> Any:
    """``pytest.approx(value, abs=1e-9)``: simulated times are compared to 1e-9 s."""
    return pytest.approx(value, abs=1e-9)


def until(env: simpy.Environment, t: float) -> Iterator[simpy.Event]:
    """Wait until exactly `t`, not earlier than now (the coordinator's ``_until`` without its shortening): a timeout of
    ``t - now``, then, when the float sum fell short of `t`, a second of the exact difference. A sum that overshoots `t`
    is not corrected; callers check the instant they need."""
    yield env.timeout(t - float(env.now))
    if env.now < t:
        yield env.timeout(t - env.now)


def until_done(env: simpy.Environment, mission: Mission, field: str = "concluded_at") -> Iterator[simpy.Event]:
    """Wait, in steps of 0.5 s, until `mission`'s `field` (an instant attribute) is set."""
    while getattr(mission, field) is None:
        yield env.timeout(0.5)


class Watching:
    """A barrier slot that listens to `listens`, records each raised pair of each ask as ``(now, trigger value, subject
    id)`` in `raised`, and decides nothing."""

    def __init__(self, listens: frozenset[StrEnum]) -> None:
        self.listens = listens
        self.raised: list[tuple[float, str, str | None]] = []

    def decide(self, view: PlantView) -> None:
        self.raised += [(view.now, str(trigger), getattr(subject, "id", None)) for trigger, subject in view.raised()]


class CountingStream(random.Random):
    """A stream that counts its calls of ``random()`` (the gamma and binomial draws call it too)."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self.count = 0

    def random(self) -> float:
        self.count += 1
        return super().random()


class ScriptedStream(random.Random):
    """A stream whose ``random()`` returns the scripted values in turn."""

    def __init__(self, *values: float) -> None:
        super().__init__(0)
        self.values = list(values)

    def random(self) -> float:
        return self.values.pop(0)
