"""The plant's builder and its preflight.

``build_plant(env, config, controller=, demand=)`` checks everything before it declares or creates anything, then
declares the plant's network on the environment's layout and builds the plant's components, vehicles, fleets and
coordinator on the node ids of :mod:`simulatte.intralogistics.plant.network`. Entity names are never of the form
``<kind>-<n>`` with an integer ``n`` and never a node's id: ``stand-L<i>``, ``line-L<i>``, ``rack-W<k>``,
``area-<g>.<a>``, ``dock-D<g>``, ``parking-<f>``, ``station-<f>``, ``fleet-<f>``, the vehicles ``<f>-<i>`` and
``coordinator``; the trucks the coordinator admits during the run are ``truck-order-<sequence>``.
"""

from __future__ import annotations

import heapq
import math
import warnings
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, cast

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType, LiftSpeeds
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.dock import Dock, Truck
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.metrics import FleetKPIs, TrafficKPIs
from simulatte.intralogistics.pallet import Pallet, Position
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.plant.config import (
    STAGING_COLUMNS,
    STAGING_ROWS,
    TRUCK_BED_LENGTH,
    TRUCK_BED_WIDTH,
    PlantConfig,
    VehicleConfig,
)
from simulatte.intralogistics.plant.control import PlantController
from simulatte.intralogistics.plant.coordinator import TRUCK_PREFIX, PlantCoordinator
from simulatte.intralogistics.plant.demand import DemandContext, DemandTrace
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.plant.geometry import Box, PlantGeometry, WarehouseDimensions, plant_geometry
from simulatte.intralogistics.plant.holders import LineStand, ShippingArea, WarehouseRack
from simulatte.intralogistics.plant.kpis import PlantCollectors, PlantKPIs
from simulatte.intralogistics.plant.network import PlantNetwork, plant_network
from simulatte.intralogistics.plant.production import ProductionLine
from simulatte.intralogistics.plant.reference import _NamedEnergyAware
from simulatte.intralogistics.plant.rules import PlantRules
from simulatte.intralogistics.plant.validation import ConfigError, validate
from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.stand import Stand
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.layout import Footprint, LayoutError, Point

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.plant.demand import DemandFactory
    from simulatte.intralogistics.plant.geometry import AisleGeometry
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.traffic import TrafficController
    from simulatte.kpi import Collector

__all__ = [
    "SLOT_NAMES",
    "Plant",
    "Preflight",
    "PreflightError",
    "build_plant",
    "plant_environment",
    "preflight",
]

SLOT_NAMES = (
    "area_assignment",
    "storage",
    "retrieval",
    "missions_ab",
    "missions_c",
    "rest",
    "charging",
    "traffic",
    "routing",
)
"""The plant's slots, in the order the preflight lists them."""

_DECISION_SLOT = ("a decision slot", ("listens", "decide"))
_HELPER_SLOT = ("a helper slot", ("choose",))
_SLOT_INTERFACES: Mapping[str, tuple[str, tuple[str, ...]]] = MappingProxyType(
    {
        "area_assignment": _DECISION_SLOT,
        "storage": _HELPER_SLOT,
        "retrieval": _HELPER_SLOT,
        "missions_ab": _DECISION_SLOT,
        "missions_c": _DECISION_SLOT,
        "rest": _DECISION_SLOT,
        "charging": _DECISION_SLOT,
        "traffic": ("a traffic policy", ("on_blocked", "on_deadlock", "make_way_target")),
        "routing": ("a router", ("route",)),
    }
)
"""What the preflight requires of the object of each slot, with the slot's kind: ``listens`` and the method
``decide`` of a decision slot, the method ``choose`` of a helper, the methods of a traffic policy and of a router."""

_INTERFACES = ("A", "B", "C")


# ---------------------------------------------------------------------------------------------------------------------
# The preflight


@dataclass(frozen=True)
class Preflight:
    """The slots a configuration requires of a controller (`required`, in :data:`SLOT_NAMES` order) and those of them
    the controller leaves empty (`missing`)."""

    required: tuple[str, ...]
    missing: tuple[str, ...]

    @property
    def ok(self) -> bool:
        """Whether no required slot is missing."""
        return not self.missing


class PreflightError(ValueError):
    """``build_plant`` refused a controller that leaves required slots empty: `preflight` lists them."""

    def __init__(self, preflight: Preflight) -> None:
        super().__init__(preflight)
        self.preflight = preflight

    def __str__(self) -> str:
        missing = ", ".join(self.preflight.missing)
        return f"build_plant: the controller leaves the required slots empty: {missing}; nothing was built"


def preflight(config: PlantConfig, controller: PlantController) -> Preflight:
    """Check which slots a configuration requires of a controller and which of them it leaves empty.

    Required: area assignment, missions A and B, missions C, rest, traffic and routing; charging when the battery is
    active; storage and retrieval unless ``controller.uses_helpers`` is false. A joint controller (one that
    overrides ``decide``) decides for the five barrier slots itself and is required only traffic and routing.

    Args:
        config: The plant's configuration.
        controller: The controller to check.

    Returns:
        The required slots and the missing ones. :func:`build_plant` refuses a controller with a missing slot.

    Raises:
        TypeError: The controller is not a :class:`PlantController`, or a slot is given a class instead of an
            instance, or an object without the slot's interface: ``listens`` and ``decide`` for a decision slot,
            ``choose`` for storage and retrieval, ``on_blocked``, ``on_deadlock`` and ``make_way_target`` for
            traffic, ``route`` for routing. The message names every such slot, in :data:`SLOT_NAMES` order. An
            empty slot is not checked.
    """
    if not isinstance(controller, PlantController):
        raise TypeError(f"preflight: the controller of a plant is a PlantController, got {type(controller).__name__}")
    refused = [problem for name in SLOT_NAMES if (problem := _slot_problem(name, getattr(controller, name)))]
    if refused:
        raise TypeError(f"preflight: {'; '.join(refused)}; nothing was built")
    if controller.joint:
        required: tuple[str, ...] = ("traffic", "routing")
    else:
        active = config.with_defaults().energy.battery == "active"
        skipped = {"charging"} if not active else set()
        if not controller.uses_helpers:
            skipped |= {"storage", "retrieval"}
        required = tuple(name for name in SLOT_NAMES if name not in skipped)
    missing = tuple(name for name in required if getattr(controller, name) is None)
    return Preflight(required, missing)


def _slot_problem(name: str, value: object) -> str | None:
    """Why `value` is not an object of the slot `name`, or None for an empty slot or one with its interface."""
    if value is None:
        return None
    if isinstance(value, type):
        return f"the slot {name} is the class {value.__name__} (give an instance)"
    kind, interface = _SLOT_INTERFACES[name]
    lacking = [
        member
        for member in interface
        if not hasattr(value, member) or (member != "listens" and not callable(getattr(value, member)))
    ]
    if not lacking:
        return None
    return (
        f"the slot {name} is an instance of {type(value).__name__}, which has no {' and no '.join(lacking)} ({kind} "
        f"has {_listed(interface)})"
    )


def _listed(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def plant_environment(config: PlantConfig, **kwargs: Any) -> Environment:
    """Make an environment with the seed and the warm-up of a configuration.

    Args:
        config: The plant's configuration.
        **kwargs: Passed to ``Environment``.

    Returns:
        ``Environment(seed=run.seed, **kwargs)`` with the KPI warm-up ``run.warm_up``, which :func:`build_plant`
        requires the environment to have.
    """
    run = config.with_defaults().run
    env = Environment(seed=run.seed, **kwargs)
    env.configure_kpis(warmup=float(exact(run.warm_up)))  # ty: ignore[invalid-argument-type]
    return env


# ---------------------------------------------------------------------------------------------------------------------
# The plant


@dataclass(frozen=True, eq=False)
class Plant:
    """What :func:`build_plant` built: the environment and the configuration, the geometry and the
    network, the coordinator, the production lines and their stands by line, the racks by service aisle, the staging
    areas by dock then area, the docks, the fleets (``"A"``, ``"B"``, ``"C"`` under separate management, ``"AB"``,
    ``"C"`` under shared), the parking areas and the stations by interface, the traffic controller, the router, and
    the end of the run ``horizon``, ``t_1 = warm_up + observation_duration``.

    Attributes:
        env: The environment.
        config: The configuration, as given.
        geometry: The plant's geometry.
        network: The plant's network.
        coordinator: The plant's coordinator.
        lines: The production lines, by index.
        stands: The lines' stands, by line.
        racks: The racks, by service aisle.
        areas: The staging areas, by dock then area.
        docks: The docks, by index.
        fleets: The fleets by key: ``"A"``, ``"B"`` and ``"C"`` under separate management, ``"AB"`` and ``"C"``
            under shared.
        parking: The parking areas, by interface.
        stations: The charging stations, by interface.
        traffic_controller: The traffic controller shared by the fleets.
        router: The router of the fleets.
        horizon: The end of the run, ``warm_up + observation_duration``, in seconds.
    """

    env: Environment
    config: PlantConfig
    geometry: PlantGeometry
    network: PlantNetwork
    coordinator: PlantCoordinator
    lines: tuple[ProductionLine, ...]
    stands: tuple[Stand, ...]
    racks: tuple[Rack, ...]
    areas: tuple[StagingArea, ...]
    docks: tuple[Dock, ...]
    fleets: Mapping[str, Fleet]
    parking: Mapping[str, ParkingArea]
    stations: Mapping[str, ChargingStation]
    traffic_controller: TrafficController
    router: Router
    horizon: float

    def fleet_of(self, role: Literal["A", "B", "C"]) -> Fleet:
        """The fleet that serves a role.

        Args:
            role: ``"A"`` (lines to racks), ``"B"`` (racks to staging) or ``"C"`` (staging to trucks).

        Returns:
            The fleet of that role: the AB fleet for A and B under shared management.

        Raises:
            ValueError: `role` is not one of the three.
        """
        fleet = self.fleets.get(role)
        if fleet is None and role in ("A", "B"):
            fleet = self.fleets.get("AB")
        if fleet is None:
            raise ValueError(f"fleet_of: the role is 'A', 'B' or 'C', got {role!r}")
        return fleet

    def orders(self) -> tuple[ShippingOrder, ...]:
        """The orders issued so far, by sequence.

        Returns:
            The orders, completed ones included, by sequence.
        """
        return self.coordinator.orders()

    @property
    def demand_trace(self) -> DemandTrace:
        """The demand trace of the orders issued so far: a run given a trace has, at its end, that trace's
        ``until(horizon)``."""
        return self.coordinator.demand_trace

    def run(self) -> None:
        """Run the environment to the horizon: events at the horizon are not processed."""
        self.env.run(until=self.horizon)

    def attach_kpis(self) -> PlantCollectors:
        """Attach the plant's KPI collectors and return them.

        Attaches :class:`PlantKPIs` to the coordinator, and a ``FleetKPIs`` and a ``TrafficKPIs`` to every fleet.
        Call it before the run starts: KPIs attached later would miss the start of the window. Collectors are
        observers, so attaching them changes no draw, decision or digest.

        The two count the travel inside a truck differently: :class:`PlantKPIs` leaves it out of
        ``<t>_service_time_mean``, and ``FleetKPIs`` includes it in ``time_service``.

        Returns:
            The plant's collectors, and each fleet's under its key of :attr:`fleets`.

        Raises:
            RuntimeError: The environment is already activated. Nothing is attached.
            ValueError: A collector of the environment already produces one of these KPIs. Nothing is attached.
        """
        env = self.env
        if env.activated:
            raise RuntimeError(
                "Plant.attach_kpis: the environment is activated; attach the KPIs before the run (plant.run() or "
                "env.activate()); nothing was attached"
            )
        plant = PlantKPIs(self)
        fleets = {key: FleetKPIs(fleet) for key, fleet in self.fleets.items()}
        traffic = {key: TrafficKPIs(fleet) for key, fleet in self.fleets.items()}
        collectors = [plant, *fleets.values(), *traffic.values()]

        def keys(of: Sequence[Collector]) -> set[str]:
            return {f"{collector.scope.id}/{kpi.name}" for collector in of for kpi in collector.kpis}

        clash = sorted(keys(collectors) & keys(env.collectors))
        if clash:
            raise ValueError(
                f"Plant.attach_kpis: the environment's collectors already produce {len(clash)} of these KPIs, "
                f"first {', '.join(clash[:3])}; nothing was attached"
            )
        for collector in collectors:
            collector.attach(env)
        return PlantCollectors(plant=plant, fleets=MappingProxyType(fleets), traffic=MappingProxyType(traffic))


# ---------------------------------------------------------------------------------------------------------------------
# The builder


def _network_declared(env: Environment) -> bool:
    """Whether the layout of `env` holds a network declaration, read as ``build_simple_system`` reads it: from the
    declarations, without freezing or generating the network."""
    layout = env._layout
    if layout is None:  # no layout yet, so no declaration: reading env.layout would create one
        return False
    coordinator = layout._coordinator
    return any("network" in patch for _, patch in coordinator._code) or (
        coordinator.values.at(("network", "type"), explicit=True).state == "present"
    )


def build_plant(
    env: Environment, config: PlantConfig, *, controller: PlantController, demand: DemandFactory | DemandTrace
) -> Plant:
    """Build a plant on an environment.

    Everything is checked before anything is declared or created, so a refused build leaves the environment as it
    was. The build then declares the plant's network on the environment's layout and creates, all before
    activation:

    - the traffic controller, shared by every fleet: a ``ReservationController`` with the configuration's
      ``node_capacity``, ``passing_speed`` and ``controller.traffic`` as its policy under ``congestion``, else a
      ``FreeFlowController``; and ``controller.routing`` as the router of every fleet;
    - a production line ``line-L<i>`` with its stand ``stand-L<i>`` per line, a rack ``rack-W<k>`` per service aisle,
      a staging area ``area-<g>.<a>`` per area and a dock ``dock-D<g>`` per dock, and per interface ``f`` a parking
      area ``parking-<f>`` with ``parking_capacity[f]`` places and a station ``station-<f>`` with ``N_f`` places;
    - the fleets ``fleet-A``, ``fleet-B`` and ``fleet-C`` under separate management, or ``fleet-AB`` and ``fleet-C``
      under shared, with their vehicles ``<f>-<i>``, each parked on its interface's parking node, with
      ``initial_charge x E_max`` when the battery is active;
    - the coordinator ``coordinator``, whose intake starts at activation: it calls the demand factory then, or
      issues a trace's orders at their times, and records the demand trace of the run
      (:attr:`Plant.demand_trace`).

    Each slot of the controller that defines ``attach`` is given, once, the environment's random stream
    ``policy.<slot name>``. The environment's seed is used, never ``run.seed``.

    The charging slot ``EnergyAware`` chosen by its registry name, with no ``reserve``, takes the reserve the build
    derives from the plant's network (0 with an inactive battery).

    Args:
        env: The environment to build on: not activated, without a coordinator or a declared network, and with
            the KPI warm-up ``run.warm_up`` (:func:`plant_environment` makes one).
        config: The plant's configuration.
        controller: The controller with the policy of every slot the configuration requires (see
            :func:`preflight`).
        demand: The demand of the run: a factory called once with a
            :class:`~simulatte.intralogistics.plant.demand.DemandContext`, such as ``builtin_demand()``, or a
            :class:`~simulatte.intralogistics.plant.demand.DemandTrace` to replay.

    Returns:
        The plant: its components, fleets and coordinator, and the end of the run.

    Raises:
        ConfigError: ``validate(config)`` finds an error. It lists every one.
        TypeError: A slot is given a class or an object without the slot's interface (from :func:`preflight`), or
            `demand` is neither a trace nor callable.
        PreflightError: The controller leaves a required slot empty.
        ValueError: `env` has a coordinator; ``env.warmup`` differs from ``run.warm_up``; a trace's SKUs are not
            the configuration's in master order; an entity of `env` has a name the plant gives (to a component, a
            node, a zone or a segment, or one starting with ``truck-order-``); or the reserve that ``EnergyAware``
            by its name needs in this plant is not below its ``until`` (the message gives the least ``E_max`` that
            passes, or the ``until`` to raise). A demand factory's own ``check(config)`` may also raise.
        RuntimeError: `env` is activated, or the named ``EnergyAware`` already took its reserve from another plant.
        LayoutError: A network is already declared on the layout of `env`.

    Warns:
        BatteryWarning: The reserve of the named ``EnergyAware`` is above half of its ``until``. It is raised
            before anything is built, and the build goes on.
    """
    errors = [problem for problem in validate(config) if problem.severity == "error"]
    if errors:
        raise ConfigError(errors)
    checked = preflight(config, controller)
    if not checked.ok:
        raise PreflightError(checked)
    existing = Coordinator.of(env)
    if existing is not None:
        raise ValueError(f"build_plant: the environment has the coordinator {existing.id}; a plant brings its own")
    if env.activated:
        raise RuntimeError("build_plant: the environment is activated; a plant is built before activation")
    if _network_declared(env):
        raise LayoutError("build_plant: a network is declared on the layout; a plant declares its own")
    c = config.with_defaults()
    warm_up = float(exact(c.run.warm_up))  # ty: ignore[invalid-argument-type]
    if env.warmup != warm_up:
        raise ValueError(
            f"build_plant: the environment's warm-up is {env.warmup!r} and run.warm_up is {warm_up!r}; build the "
            "environment with plant_environment(config) or env.configure_kpis(warmup=...); in an experiment, set "
            "the model's warmup= and run.warm_up of the configuration file to the same value"
        )
    if isinstance(demand, DemandTrace):  # a replayed trace's SKUs must be the configuration's, in master order
        skus = tuple(record.id for record in c.demand.skus or ())
        if demand.skus != skus:
            raise ValueError(
                f"build_plant: the demand trace's SKUs {list(demand.skus)!r} are not the configuration's in master "
                f"order, {list(skus)!r}; nothing was built"
            )
    else:
        if not callable(demand):
            raise TypeError(
                f"build_plant: demand is a factory called with a DemandContext, got {type(demand).__name__}"
            )
        check = getattr(demand, "check", None)
        if callable(check):
            check(config)
    builder = _Builder(env, config, c, controller, demand)
    taken = sorted(name for name in builder.names() if env.entities.is_named(name))
    # the trucks' names are given during the run; a name explicitly given before, live or retired, would collide
    taken += sorted(name for name in env.entities._names if name.startswith(TRUCK_PREFIX))
    if taken:
        raise ValueError(
            f"build_plant: the environment already holds entities named {', '.join(map(repr, taken))}, names the "
            "plant gives to its components, nodes, zones or segments, or to its trucks (truck-order-*); nothing was "
            "built"
        )
    charging = controller.charging
    if not isinstance(charging, _NamedEnergyAware):
        return builder.build()
    # EnergyAware by its name takes the plant's reserve, checked before the build and taken once it succeeded
    charging._check_unset()
    reserve = _named_reserve(builder.network, c) if c.energy.battery == "active" else 0.0
    until = charging.until
    if not reserve < until or reserve > until / 2:
        sizes = _Sizes(_reserve_energy(builder.network, c), reserve, until)
        terms = _reserve_terms(builder.network, c)
        if not reserve < until:
            raise ValueError(
                f"build_plant: EnergyAware by its name needs a reserve of {reserve:.4g} of E_max in this plant, "
                f"not below its until={until}: {terms}; {sizes.refusal_advice()}; or give EnergyAware a reserve of "
                "your own; nothing was built"
            )
        # a battery too small to run at; warned before the build, so that an error filter builds nothing
        warnings.warn(
            f"build_plant: EnergyAware by its name derived a reserve of {reserve:.4g} of E_max, more than half of "
            f"its until={until}: {terms}; the vehicles keep more of each charge in reserve than they work with, "
            f"and their traffic to and from the stations can deadlock: {sizes.warning_advice(c.energy.E_max)}",
            BatteryWarning,
            stacklevel=2,
        )
    plant = builder.build()
    charging._derive(reserve)
    return plant


class BatteryWarning(UserWarning):
    """``build_plant`` is building a plant whose battery is too small to run at.

    The reserve that ``EnergyAware`` by its name derives from the plant is more than half of its ``until``: the
    vehicles keep more of each charge in reserve than they work with, and their traffic to and from the stations can
    deadlock. A build is refused only for a reserve not below ``until``, but a battery that passes that test is not
    yet one to run at.

    The warning names the least ``E_max`` that keeps the reserve at half of ``until`` or below, or the ``until`` to
    raise when that is the small term. It is raised before the build, so an error filter on its category builds
    nothing."""


@dataclass(frozen=True)
class _Sizes:
    """The sizes the refusal and the warning of the named reserve suggest, each the least value with four
    significant digits that the build's own test accepts: `energy`, the bound's energy in kWh, over ``E_max`` is the
    reserve, refused when not below ``until`` and warned of when above half of it."""

    energy: float
    reserve: float
    until: float

    def passing_e_max(self) -> Decimal:
        return _least_on_grid(self.energy / self.until, lambda e_max: self.energy / float(e_max) < self.until)

    def running_e_max(self) -> Decimal:
        return _least_on_grid(
            2 * self.energy / self.until, lambda e_max: not self.energy / float(e_max) > self.until / 2
        )

    def passing_until(self) -> Decimal:
        return _least_on_grid(self.reserve, lambda until: self.reserve < float(until))

    def running_until(self) -> Decimal:
        return _least_on_grid(2 * self.reserve, lambda until: not self.reserve > float(until) / 2)

    def refusal_advice(self) -> str:
        until, passing = self.until, _text(self.passing_e_max())
        if self.passing_until() <= 1:
            running = self.running_until()
            advice = (
                f"until={until} is the small term: raise until to {_text(self.passing_until())} or more (at most 1)"
            )
            advice += (
                f", and to {_text(running)} or more to build without a BatteryWarning"
                if running <= 1
                else ", though with any until up to 1 the build warns (BatteryWarning)"
            )
            advice += f"; with until={until} the least E_max that passes is {passing} kWh"
            closing = "build_plant warns (BatteryWarning)"  # `until` is the small term, so no word on the battery
        else:
            advice = (
                f"the battery is too small for this plant: the least E_max that passes with until={until} is {passing} "
                "kWh"
            )
            closing = "build_plant warns that the battery is too small to run at (BatteryWarning)"
        return (
            f"{advice}; a battery that only passes is not a size to run at: with until={until}, below "
            f"{_text(self.running_e_max())} kWh {closing}"
        )

    def warning_advice(self, e_max: object) -> str:
        running = self.running_until()
        if running <= 1:
            return f"until={self.until} is the small term: raise until to {_text(running)} or more (at most 1)"
        return (
            f"the battery of {e_max} kWh is too small to run at; the least E_max that keeps the reserve at half of "
            f"until or below is {_text(self.running_e_max())} kWh"
        )


def _least_on_grid(estimate: float, passes: Callable[[Decimal], bool]) -> Decimal:
    """The least number with the four significant digits of `estimate` (positive) for which `passes`, a test monotone
    in its argument, holds: from the grid point at or below `estimate`, down while the point below passes, then up while
    it does not. Each candidate is tested as the decimal a user would write, so a float round trip that lands one ulp
    off the bound cannot suggest a refused value."""
    exact_value = Decimal(estimate)  # the float's exact binary value
    step = Decimal(1).scaleb(exact_value.adjusted() - 3)
    value = (exact_value / step).to_integral_value(rounding=ROUND_FLOOR) * step
    while value - step > 0 and passes(value - step):
        value -= step
    while not passes(value):
        value += step
    return value


def _text(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _reserve_terms(network: PlantNetwork, c: PlantConfig) -> str:
    """The derivation of the named reserve in words: the metres of the bound and their terms, the energy
    at the plant's consumption, and ``E_max``."""
    outside, way = _travel_terms(network)
    bed = float(TRUCK_BED_LENGTH)
    metres = 4.0 * (outside + 2.0 * way) + bed
    per_metre = c.energy.consumption_by_meter
    return (
        f"the energy of {metres:.1f} m, 4 x (D + 2 x W) + bed with D {outside:.1f} m, W {way:.1f} m and the bed "
        f"{bed:.1f} m, {float(exact(per_metre)) * metres:.4g} kWh at {per_metre} kWh a metre, "  # ty: ignore[invalid-argument-type]
        f"against E_max {c.energy.E_max} kWh"
    )


class _Builder:
    """One build: the configuration with its defaults (`c`), its geometry and network, and the components made."""

    def __init__(
        self,
        env: Environment,
        config: PlantConfig,
        c: PlantConfig,
        controller: PlantController,
        demand: DemandFactory | DemandTrace,
    ) -> None:
        self.env = env
        self.config = config
        self.c = c
        self.controller = controller
        self.demand = demand
        self.geometry = plant_geometry(config)
        self.network = plant_network(self.geometry, config)

    def count(self, path: str) -> int:
        return cast("int", self.c.get(path))

    def real(self, path: str) -> Fraction:
        return exact(self.c.get(path))

    def build(self) -> Plant:
        env, c, geometry = self.env, self.c, self.geometry
        layout = env.layout
        layout.set_network(self.network.explicit())
        node = layout.node
        graph = layout.graph()
        controller = self.controller

        traffic: TrafficController
        if c.network.congestion:
            reservation = ReservationController(
                env=env,
                graph=graph,
                node_capacity=self.count("network.node_capacity"),
                policy=controller.traffic,
                # an aisle is governed by its zone alone, as a staging row is: no traffic corridor over its nodes
                no_corridor=self.network.aisle_nodes(),
                passing_speed=None if c.network.passing_speed is None else float(exact(c.network.passing_speed)),
            )
            traffic = cast("TrafficController", reservation)
        else:
            traffic = FreeFlowController()  # without congestion, controller.traffic is not used
        router = cast("Router", controller.routing)

        stands = tuple(
            LineStand(env=env, name=f"stand-L{i}", node=node(f"L{i}")) for i in range(1, len(geometry.lines) + 1)
        )
        lines = tuple(
            ProductionLine(env=env, name=f"line-L{i}", node=node(f"L{i}"), stand=stand, index=i)
            for i, stand in enumerate(stands, start=1)
        )
        racks = tuple(self.rack(aisle) for aisle in geometry.aisles)
        areas = tuple(self.area(index) for index in range(len(geometry.areas)))
        docks = tuple(
            Dock(
                env=env,
                name=f"dock-D{g}",
                node=node(f"D{g}"),
                length=float(TRUCK_BED_LENGTH),
                width=float(TRUCK_BED_WIDTH),
            )
            for g in range(len(geometry.docks))
        )
        vehicles = {f: self.count(f"fleets.N_{f}") for f in _INTERFACES}
        parking = {
            f: ParkingArea(
                env=env, name=f"parking-{f}", node=node(f"P{f}"), capacity=self.count(f"network.parking_capacity.{f}")
            )
            for f in _INTERFACES
        }
        stations = {
            f: ChargingStation(env=env, name=f"station-{f}", node=node(f"S{f}"), n_slots=vehicles[f])
            for f in _INTERFACES
        }

        rules = PlantRules()
        fleets: dict[str, Fleet] = {}
        for key, vehicle, starts in self.fleet_plan():
            kind = self.vehicle_type(key, vehicle, lifts=key != "C")
            members = [self.vehicle(kind, f"{key}-{i}", f, parking[f]) for i, f in enumerate(starts, start=1)]
            fleets[key] = Fleet(
                env=env,
                graph=graph,
                vehicles=members,
                parking_areas=[parking["A"], parking["B"]] if key == "AB" else [parking[key]],
                # stations A and B admit fleets A and B, or AB; station C admits fleet C
                charging_stations=[stations["C"]] if key == "C" else [stations["A"], stations["B"]],
                traffic_controller=traffic,
                router=router,
                rules=rules,
                name=f"fleet-{key}",
            )

        skus = tuple(SKU(record.id, 1.0, 1.0) for record in c.demand.skus or ())
        horizon = float(self.real("run.warm_up") + self.real("run.observation_duration"))
        context = DemandContext(
            skus=tuple(sku.id for sku in skus),
            Q=self.count("demand.Q"),
            config=c.demand,
            k=float(self.real("production.k")),
            _env=env,
        )
        coordinator = PlantCoordinator(
            env=env,
            fleets=list(fleets.values()),
            controller=controller,
            demand=self.demand,
            context=context,
            skus=skus,
            lines=lines,
            racks=racks,
            areas={area: docks[box.dock] for area, box in zip(areas, geometry.areas, strict=True)},
            aisles={
                zone: tuple(member for member in self.network.zones[zone]["members"] if isinstance(member, str))
                for zone in self.network.aisle_zones
            },
            roles={role: fleets["AB"] if fleets.get(role) is None else fleets[role] for role in ("A", "B")}
            | {"C": fleets["C"]},
            config=c,
            horizon=horizon,
            name="coordinator",
        )
        rules.bind(coordinator)
        for name in SLOT_NAMES:  # a slot that draws has its own stream, so a policy changes no other draw
            attach = getattr(getattr(controller, name), "attach", None)
            if callable(attach):
                attach(env.rng("policy." + name))
        return Plant(
            env=env,
            config=self.config,
            geometry=geometry,
            network=self.network,
            coordinator=coordinator,
            lines=lines,
            stands=stands,
            racks=racks,
            areas=areas,
            docks=docks,
            fleets=MappingProxyType(fleets),
            parking=MappingProxyType(parking),
            stations=MappingProxyType(stations),
            traffic_controller=traffic,
            router=router,
            horizon=horizon,
        )

    def fleet_plan(self) -> list[tuple[str, VehicleConfig, list[str]]]:
        """Each fleet's key, vehicle parameters and the interface whose parking node each of its vehicles starts on,
        in vehicle order: ``A``, ``B``, ``C`` under separate management; ``AB`` (the parameters of A, its
        first ``N_A`` vehicles at A and the others at B) and ``C`` under shared management."""
        c = self.c
        vehicles = {f: self.count(f"fleets.N_{f}") for f in _INTERFACES}
        plan: list[tuple[str, VehicleConfig, list[str]]]
        if c.fleets.management_AB == "shared":
            plan = [("AB", c.fleets.A, ["A"] * vehicles["A"] + ["B"] * vehicles["B"])]
        else:
            plan = [(f, getattr(c.fleets, f), [f] * vehicles[f]) for f in ("A", "B")]
        plan.append(("C", c.fleets.C, ["C"] * vehicles["C"]))
        return plan

    def names(self) -> list[str]:
        """Every entity name the build gives: the components, the fleets, the vehicles and the coordinator; the bindings
        of the network's nodes; and, under ``congestion``, the reservation controller's zones and segments (on the
        plant's network it derives no corridor)."""
        geometry = self.geometry
        names = [f"stand-L{i}" for i in range(1, len(geometry.lines) + 1)]
        names += [f"line-L{i}" for i in range(1, len(geometry.lines) + 1)]
        names += [f"rack-W{aisle.index}" for aisle in geometry.aisles]
        names += [f"area-{area.dock}.{area.index}" for area in geometry.areas]
        names += [f"dock-D{g}" for g in range(len(geometry.docks))]
        names += [f"{kind}-{f}" for kind in ("parking", "station") for f in _INTERFACES]
        for key, _, starts in self.fleet_plan():
            names += [f"fleet-{key}", *(f"{key}-{i}" for i in range(1, len(starts) + 1))]
        names.append("coordinator")
        graph = self.network.graph
        names += [node.id for node in graph.nodes]
        if self.c.network.congestion:
            names += list(self.network.zones)
            names += sorted({f"{min(a.id, b.id)}~{max(a.id, b.id)}" for a in graph.nodes for b in graph.neighbors(a)})
        return names

    # Components

    def rack(self, aisle: AisleGeometry) -> Rack:
        """The rack of service aisle `aisle`: its verticals' nodes, the level heights, both sides,
        ``R`` places per span; its outline constants from the geometry (:func:`_rack_box`) and its heading along the
        aisle, given always since a rack of one vertical has none from its nodes."""
        env = self.env
        dimensions = WarehouseDimensions.from_config(self.c)
        bay, depth, aisle_width, heading = _rack_frame(dimensions)
        k = aisle.index
        rack = WarehouseRack(
            env=env,
            name=f"rack-W{k}",
            aisle=[env.layout.node(f"W{k}:{v}") for v in range(len(aisle.verticals))],
            levels=[float(height) for height in self.geometry.level_heights],
            sides=("left", "right"),
            places_per_span=dimensions.R,
            bay_width=float(bay),
            depth=float(depth),
            aisle_width=float(aisle_width),
            heading=heading,
        )
        _place(env, rack, _rack_box(aisle, dimensions), heading)
        return rack

    def area(self, index: int) -> StagingArea:
        """The staging area of `index`: ``rows[r - 1][c - 1]`` the position (r, c), each row's
        access nodes, drop-offs entering from the warehouse side and pick-ups from the dock side, the pallet's
        longitudinal and transverse sides as pitch and the grid's margins; heading 0, along its rows."""
        env, geometry = self.env, self.geometry
        box = geometry.areas[index]
        name = f"SA{box.dock}.{box.index}"
        ref = env.layout.node
        area = ShippingArea(
            env=env,
            name=f"area-{box.dock}.{box.index}",
            rows=[
                [ref(f"{name}:{r}.{col}") for col in range(1, STAGING_COLUMNS + 1)] for r in range(1, STAGING_ROWS + 1)
            ],
            access=[(ref(f"{name}:{r}.in"), ref(f"{name}:{r}.out")) for r in range(1, STAGING_ROWS + 1)],
            drop_off="start",
            pick_up="end",
            pitch=(float(geometry.pallet_longitudinal_side), float(geometry.pallet_transverse_side)),
            margin=(float(geometry.margin_x), float(geometry.margin_y)),
            heading=0.0,
        )
        _place(env, area, box.box, 0.0)
        return area

    def vehicle_type(self, key: str, vehicle: VehicleConfig, *, lifts: bool) -> AGVType:
        """The vehicle type of fleet `key`, read from `vehicle`."""
        return _vehicle_type(key, vehicle, self.c, lifts=lifts)

    def vehicle(self, kind: AGVType, name: str, interface: str, area: ParkingArea) -> AGV:
        """The vehicle `name`, started on the parking node of `interface` and parked in its area `area`, with
        ``initial_charge x E_max`` when the battery is active."""
        env = self.env
        agv = AGV(env=env, agv_type=kind, agv_id=name, initial_node=env.layout.node(f"P{interface}"))
        if agv.battery is not None:
            agv.battery.level = float(self.real("energy.initial_charge") * self.real("energy.E_max"))
        area.arrive(agv)
        return agv


def _lifting(item: Pallet | Position) -> bool:
    """A vehicle of fleet A or B serves stands, racks and staging areas (the pallet's holder, a position's)."""
    return isinstance(_holder(item), (Stand, Rack, StagingArea))


def _loading(item: Pallet | Position) -> bool:
    """A vehicle of fleet C serves staging areas and trucks."""
    return isinstance(_holder(item), (StagingArea, Truck))


def _holder(item: Pallet | Position) -> object:
    position = item.holder if isinstance(item, Pallet) else item
    return position.holder if isinstance(position, Position) else None


def _reserve_energy(network: PlantNetwork, c: PlantConfig) -> float:
    """The energy of the named reserve's bound in kWh: ``consumption_by_meter`` times ``4 * T +
    truck_bed_length`` metres, T :func:`_travel_bound`."""
    per_metre = float(exact(c.energy.consumption_by_meter))  # ty: ignore[invalid-argument-type]
    return per_metre * (4.0 * _travel_bound(network) + float(TRUCK_BED_LENGTH))


def _named_reserve(network: PlantNetwork, c: PlantConfig) -> float:
    """The reserve of ``EnergyAware`` by its registry name in the plant of `network`, a share of ``E_max``: the
    energy of ``4 * T + truck_bed_length`` metres, T :func:`_travel_bound`.

    Between two decision points of the charging slot a vehicle makes at most four travels: the rest of a rest or
    make-way move, a mission's unloaded and loaded travels (the ready rule does not see a mission given during a
    move) and then the way from the destination to a station; and inside a truck it travels the bed's length.
    So a vehicle the slot leaves uncharged with more than the way to a station plus this reserve still has the way to a
    station at the next decision point."""
    capacity = float(exact(c.energy.E_max))  # ty: ignore[invalid-argument-type]
    return _reserve_energy(network, c) / capacity


def _travel_bound(network: PlantNetwork) -> float:
    """The longest travel of a vehicle over `network` on the routes of ``ShortestDistanceRouter``, in metres:
    ``D + 2 * W``, by arc length (:func:`_travel_terms`)."""
    outside, way = _travel_terms(network)
    return outside + 2.0 * way


def _travel_terms(network: PlantNetwork) -> tuple[float, float]:
    """``(D, W)`` of the longest travel over `network`, in metres, by arc length.

    A travel is composed by ``lane_route``: the way out of the row the vehicle stands in, by the side it entered, a
    route outside the rows, which avoids every node of a row but the travel's own way out and way in, and the way into
    the row of its destination's position. ``W`` is the longest way between a row's junction and a position of the row
    entered from that side (the access node's arc to the junction and the in-row path to the farthest position), and
    ``D`` the longest of the shortest routes between two nodes outside the rows over the network without the rows'
    nodes: the route outside the rows runs from a junction, or the travel's origin, to a junction, or its destination,
    and the router answers the shortest such route. A travel that neither starts nor ends in a row is at most ``D``."""
    graph = network.graph
    by_id = {node.id: node for node in graph.nodes}
    rows = [
        [by_id[member] for member in zone["members"] if isinstance(member, str)]
        for zone_id, zone in network.zones.items()
        if zone_id.startswith("lane:")
    ]
    in_rows = {node for row in rows for node in row}
    way = 0.0
    for row in rows:  # (access, positions..., access): from each access node to the position farthest from it
        for path in (row[:-1], row[:0:-1]):
            arc = next(arc for target, arc in graph.outgoing(path[0]) if target not in in_rows)  # to the junction
            way = max(way, cast("float", arc.length) + graph.path_length(path))
    outside = 0.0
    for source in graph.nodes:
        if source in in_rows:
            continue
        reached = {source: 0.0}
        heap: list[tuple[float, int, Node]] = [(0.0, 0, source)]
        pushed = 0
        while heap:
            length, _, node = heapq.heappop(heap)
            if length > reached[node]:
                continue
            outside = max(outside, length)
            for target, arc in graph.outgoing(node):
                further = length + cast("float", arc.length)
                if target not in in_rows and further < reached.get(target, math.inf):
                    reached[target] = further
                    pushed += 1
                    heapq.heappush(heap, (further, pushed, target))
    return outside, way


def _vehicle_type(key: str, vehicle: VehicleConfig, c: PlantConfig, *, lifts: bool) -> AGVType:
    """The vehicle type of fleet `key`.

    Motion: a trapezoidal profile at ``v_unloaded`` with the fleet's acceleration and deceleration, ``v_loaded`` with
    a pallet on board (a load factor ``v_loaded / v_unloaded`` for any positive weight), never slowed by its battery.
    ``t_pickup_base`` and ``t_dropoff_base`` are the load and unload times; ``vehicle_length``, ``min_gap`` and, when
    given, ``vehicle_width`` the vehicle's length, gap and width. Compatibility: fleets A and B lift (their four
    vertical speeds) and serve stands, racks and staging areas; fleet C does not lift and serves staging areas
    and trucks. Energy: with the battery active, a capacity of ``E_max``, a drain of ``consumption_by_meter`` per metre
    loaded or not and at any speed, a recharge at ``charging_rate``, and no idle power; inactive, no battery.
    """

    def real(name: str) -> Fraction:
        return exact(getattr(vehicle, name))

    unloaded, loaded = real("v_unloaded"), real("v_loaded")
    factor = float(loaded / unloaded)
    profile = TrapezoidalProfile(
        max_speed=float(unloaded),
        acceleration=float(real("acceleration")),
        deceleration=float(real("deceleration")),
        battery_degradation_fn=_full_speed,
        load_speed_factor_fn=lambda weight: factor if weight > 0 else 1.0,
    )
    energy = c.energy
    capacity: float | None = None
    depletion_fn: Callable[[float, float, float], float] | None = None
    recharge_fn: Callable[[float, float], float] | None = None
    if energy.battery == "active":
        capacity = float(exact(energy.E_max))  # ty: ignore[invalid-argument-type]
        per_metre = float(exact(energy.consumption_by_meter))  # ty: ignore[invalid-argument-type]
        rate = float(exact(energy.charging_rate))  # ty: ignore[invalid-argument-type]

        def depletion(distance: float, weight: float, speed: float) -> float:
            return per_metre * distance

        def recharge(level: float, target: float) -> float:
            return (target - level) / rate

        depletion_fn, recharge_fn = depletion, recharge
    lift = (
        LiftSpeeds(
            float(real("v_lift_loaded")),
            float(real("v_lift_unloaded")),
            float(real("v_descent_loaded")),
            float(real("v_descent_unloaded")),
        )
        if lifts
        else None
    )
    return AGVType(
        name=key,
        speed_profile=profile,
        battery_capacity=capacity,
        depletion_fn=depletion_fn,
        recharge_fn=recharge_fn,
        load_time=float(real("t_pickup_base")),
        unload_time=float(real("t_dropoff_base")),
        length=float(real("vehicle_length")),
        min_gap=float(real("min_gap")),
        width=None if vehicle.vehicle_width is None else float(real("vehicle_width")),
        compatible=_lifting if lifts else _loading,
        lift=lift,
    )


def _full_speed(level: float) -> float:
    """A battery degradation of 1 at every level: the plant's vehicles are not slowed as their battery drains."""
    return 1.0


# Placement


def _rack_frame(dimensions: WarehouseDimensions) -> tuple[Fraction, Fraction, Fraction, float]:
    """The outline constants of a rack and its heading: the bay, ``pallet_front + 2 x
    (side_clearance + upright_thickness)``, twice the distance from a vertical at either end of the aisle to the
    rack's edge; the depth of the slots on each side, ``pallet_depth + rear_clearance``; the aisle's clear width; and
    the direction of increasing verticals, 0 degrees (x) in a longitudinal warehouse and 90 (y) in a transverse one."""
    bay = dimensions.pallet_front + 2 * (dimensions.side_clearance + dimensions.upright_thickness)
    depth = dimensions.pallet_depth + dimensions.rear_clearance
    heading = 0.0 if dimensions.layout == "longitudinal" else 90.0
    return bay, depth, dimensions.aisle_clear_width, heading


def _rack_box(aisle: AisleGeometry, dimensions: WarehouseDimensions) -> Box:
    """The box of the rack of `aisle`: along the aisle, from half a bay before its first vertical to
    half a bay after its last, the edges of the warehouse in a longitudinal warehouse and those of its end aisles in a
    transverse one; across it, its module (``aisle axis -/+ module_depth / 2``). It is the outline the layout computes
    from the rack's constants (:func:`_rack_frame`)."""
    bay, _, _, heading = _rack_frame(dimensions)
    low, high = aisle.verticals[0] - bay / 2, aisle.verticals[-1] + bay / 2
    half = dimensions.module_depth / 2
    if heading == 0.0:
        return Box(low, aisle.axis - half, high, aisle.axis + half)
    return Box(aisle.axis - half, low, aisle.axis + half, high)


def _place(env: Environment, entity: Rack | StagingArea, box: Box, heading: float) -> None:
    """Place `entity` at the centre of `box`, turned by `heading` (0 or 90 degrees), its footprint the box's sides
    along and across the heading."""
    width, depth = box.x1 - box.x0, box.y1 - box.y0
    if heading != 0.0:
        width, depth = depth, width
    env.layout.place(
        entity,
        position=Point(float((box.x0 + box.x1) / 2), float((box.y0 + box.y1) / 2)),
        rotation=heading,
        footprint=Footprint(float(width), float(depth)),
    )
