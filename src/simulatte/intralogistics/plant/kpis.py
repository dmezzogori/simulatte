"""The plant's KPIs over the observation window (companion M-01 to M-15, R-05, R-08; design §6.6, W58, W82, W92, W101).

:class:`PlantKPIs` is a :class:`~simulatte.kpi.Collector` scoped to the plant's coordinator: its scalars are keyed
``"coordinator/<name>"``. It computes the measures of companion §14 that are the plant's (M-02 to M-09, M-11, M-13,
M-15) and the lines' wait for a pick-up (M-14) from the events alone and from the static description of the plant taken
when it is built (the docks, the racks and their slots, the staging areas, the lines and their stands, the holders of
each mission type, the vehicles of each fleet and the arc lengths of the plant's network); it never reads state that a
later event changes, so attaching it changes no digest, draw or decision (R-05). Vehicle time by exclusive state (M-10)
and traffic and energy (M-12) are plan 1's ``FleetKPIs`` and ``TrafficKPIs``, which
:meth:`Plant.attach_kpis <simulatte.intralogistics.plant.builder.Plant.attach_kpis>` attaches for every fleet with this
collector (:class:`PlantCollectors`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    AgvStateChanged,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    MissionStarted,
    MissionStateChanged,
    PalletCreated,
    PalletMoved,
    PalletRemoved,
    PositionReleased,
    PositionReserved,
    ServicePhase,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TruckDeparted,
)
from simulatte.intralogistics.pallet import PositionState
from simulatte.intralogistics.plant.events import (
    AreaFreed,
    OrderAssigned,
    OrderCompleted,
    OrderIssued,
    TruckAdmitted,
    TruckYardArrived,
)
from simulatte.intralogistics.plant.exact import exact
from simulatte.kpi import KPI, Collector, TimeWeighted, _ExactSum

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Mapping

    from simulatte.environment import Environment
    from simulatte.events import Event
    from simulatte.intralogistics.metrics import FleetKPIs, TrafficKPIs
    from simulatte.intralogistics.plant.builder import Plant
    from simulatte.kpi import Censoring, Clip, Cohort, Window

__all__ = ["MISSION_TYPES", "PlantCollectors", "PlantKPIs"]

MISSION_TYPES = ("a", "b", "c")
"""The mission types in the KPI names (C-03): ``a`` from a stand, ``b`` from a rack, ``c`` from a staging area."""

_TRAVEL_OR_SERVICE = frozenset(
    state.name for state in (AGVState.UNLOADED_TRAVEL, AGVState.LOADED_TRAVEL, AGVState.SERVICE)
)
"""The vehicle states of productive activity while a mission is in progress (M-11)."""

_SERVICE = AGVState.SERVICE.name


def _holder_of(position: str) -> str:
    """The holder id of a position id ``"<holder id>/<index>"``; empty for a vehicle's id."""
    return position.rpartition("/")[0]


def _kpi(
    name: str,
    unit: str,
    observation: str,
    description: str,
    *,
    aggregation: str = "mean",
    cohort: Cohort = "completed_in_window",
    clip: Clip = "none",
    censoring: Censoring = "exclude",
) -> KPI:
    return KPI(
        name,
        unit=unit,
        observation=observation,
        cohort=cohort,
        aggregation=aggregation,
        clip=clip,
        censoring=censoring,
        description=description,
    )


def _count(name: str, unit: str, description: str) -> KPI:
    return _kpi(name, unit, unit, description, aggregation="count")


def _mean(name: str, unit: str, observation: str, description: str) -> KPI:
    return _kpi(name, unit, observation, description)


def _weighted(name: str, unit: str, description: str) -> KPI:
    return _kpi(name, unit, "time_weighted", description, cohort="all", aggregation="time_weighted_mean", clip="window")


def _open(name: str, unit: str, description: str) -> KPI:
    return _kpi(name, unit, unit, description, cohort="all", clip="window", censoring="include")


_FIXED: tuple[KPI, ...] = (
    # R-08
    _kpi(
        "planned_duration", "s", "run", "The planned observation duration, observation_duration.", aggregation="value"
    ),
    _kpi(
        "observed_duration",
        "s",
        "run",
        "The length of the observation window, D_eff (R-08): the planned duration after a run to the horizon, the time "
        "from the warm-up to the failure after a failure; absent when it is not positive.",
        aggregation="value",
    ),
    # M-02, population O_W: the orders whose deadline is in the window
    _count("orders_due", "orders", "Orders whose deadline is in the window, whatever their issue (|O_W|, M-02)."),
    _count("orders_completed", "orders", "Orders of O_W completed (loading end before the window's end)."),
    _count("orders_incomplete", "orders", "Orders of O_W not completed at the window's end."),
    _count(
        "orders_completed_in_window",
        "orders",
        "Orders completed in the window, by the instant of their loading end, whatever their deadline (M-15).",
    ),
    _kpi(
        "incomplete_share",
        "fraction",
        "order",
        "orders_incomplete over orders_due; absent when O_W is empty.",
        aggregation="ratio",
    ),
    _mean("lateness_mean", "s", "order", "Mean of max(0, loading_end - deadline) over the completed orders of O_W."),
    _kpi(
        "lateness_max",
        "s",
        "order",
        "Maximum of max(0, loading_end - deadline) over the completed orders of O_W.",
        aggregation="max",
    ),
    _kpi(
        "late_share",
        "fraction",
        "order",
        "Completed orders of O_W with a positive lateness over orders_completed.",
        aggregation="ratio",
    ),
    _count("overdue_count", "orders", "Incomplete orders of O_W past their deadline at the window's end."),
    _kpi(
        "overdue_delay_mean",
        "s",
        "order",
        "Mean of the window's end less the deadline over the overdue_count orders: a minimum delay, not a final one.",
        censoring="include",
    ),
    _kpi(
        "overdue_delay_max",
        "s",
        "order",
        "Maximum of the window's end less the deadline over the overdue orders: a minimum delay.",
        aggregation="max",
        censoring="include",
    ),
    # M-03
    _count("backlog_past_deadline", "orders", "Issued orders not completed at the window's end, past their deadline."),
    _count(
        "backlog_not_past_deadline",
        "orders",
        "Issued orders not completed at the window's end, not past their deadline.",
    ),
    # M-04
    _count("yard_wait_count", "trucks", "Yard waits that ended (the truck admitted) in the window."),
    _mean("yard_wait_mean", "s", "truck", "Mean of entry - actual_arrival over the yard_wait_count waits."),
    _count("yard_wait_open_count", "trucks", "Trucks in the yard at the window's end."),
    _open("yard_wait_open_mean", "s", "Mean clipped time in the yard of the yard_wait_open_count trucks."),
    _count("dock_stay_count", "trucks", "Dock stays that ended (the truck departed) in the window."),
    _mean("dock_stay_mean", "s", "truck", "Mean of departure - entry over the dock_stay_count stays."),
    _count("dock_stay_open_count", "trucks", "Trucks at docks at the window's end."),
    _open("dock_stay_open_mean", "s", "Mean clipped time at the dock of the dock_stay_open_count trucks."),
    # M-05
    _kpi(
        "truck_throughput", "1/s", "truck", "Trucks departed in the window over observed_duration.", aggregation="rate"
    ),
    _kpi(
        "pallet_throughput",
        "1/s",
        "pallet",
        "Pallets dropped into trucks in the window over observed_duration.",
        aggregation="rate",
    ),
    # M-06
    _weighted("dock_utilization", "fraction", "Clipped occupation of all docks over N_docks x observed_duration."),
    # M-07
    _weighted("rack_occupancy_mean", "pallets", "Time-weighted pallets present in the racks."),
    _kpi(
        "rack_occupancy_max",
        "pallets",
        "time_weighted",
        "Maximum of the pallets present in the racks over the window; a value held for zero time (between two "
        "changes at one instant) is excluded.",
        cohort="all",
        aggregation="max",
        clip="window",
    ),
    _weighted("rack_occupancy_relative", "fraction", "rack_occupancy_mean over the racks' slots."),
    _weighted("rack_free_mean", "slots", "Time-weighted free rack slots (neither holding a pallet nor reserved)."),
    _weighted("rack_reserved_mean", "slots", "Time-weighted rack slots reserved for drop-offs."),
    # M-08
    _weighted("staging_pallets_mean", "pallets", "Time-weighted pallets present in all staging areas."),
    _weighted("staging_assigned_share", "fraction", "Mean over the staging areas of their share of time assigned."),
    _weighted(
        "staging_assigned_empty_share",
        "fraction",
        "Mean over the staging areas of their share of time assigned and empty.",
    ),
    # W92: the production lines' wait for a pick-up
    _weighted(
        "pickup_wait_share",
        "fraction",
        "Mean over the production lines of their share of time with a finished pallet on the stand waiting for its "
        "pick-up (W92).",
    ),
    # M-13 (W82): a standstill made visible
    _kpi(
        "traffic_wait_open_max",
        "s",
        "wait",
        "The age, clipped to the window, of the oldest traffic wait of the plant's vehicles still open at the window's "
        "end; 0 when none is open; absent when observed_duration is.",
        cohort="all",
        aggregation="max",
        clip="window",
        censoring="include",
    ),
    _kpi(
        "time_since_last_mission",
        "s",
        "run",
        "The window's end less the conclusion of the last mission of type a, b or c concluded in the window, or the "
        "window's length when none concluded in it; absent when observed_duration is.",
        cohort="all",
        aggregation="value",
        clip="window",
    ),
)


def _mission_kpis(t: str) -> tuple[KPI, ...]:
    """M-09 for the missions of type `t`."""
    return (
        _count(f"{t}_missions", "missions", f"Missions of type {t} concluded in the window."),
        _mean(f"{t}_mission_time_mean", "s", "mission", f"Mean confirmation to conclusion over {t}_missions."),
        _mean(f"{t}_active_time_mean", "s", "mission", f"Mean first start to conclusion over {t}_missions."),
        _mean(
            f"{t}_loaded_distance_mean", "m", "mission", f"Mean distance with the pallet on board over {t}_missions."
        ),
        _mean(f"{t}_unloaded_distance_mean", "m", "mission", f"Mean distance without the pallet over {t}_missions."),
        _mean(
            f"{t}_service_time_mean",
            "s",
            "mission",
            f"Mean time in service over {t}_missions, without the travel inside a truck (the split by mission phase "
            "of M-10 as amended by W87).",
        ),
        _count(
            f"{t}_open_missions", "missions", f"Missions of type {t} started and not concluded at the window's end."
        ),
        _open(f"{t}_open_partial_mean", "s", f"Mean clipped time since the first start over {t}_open_missions."),
    )


def _occupancy_kpis(prefix: str, scope: str) -> tuple[KPI, ...]:
    """M-11 for `scope` (a fleet or all vehicles)."""
    return (
        _weighted(
            f"{prefix}operational_occupancy",
            "fraction",
            f"Time of the vehicles of {scope} with a started mission, its waits included, over N x observed_duration.",
        ),
        _weighted(
            f"{prefix}productive_activity",
            "fraction",
            f"Time of the vehicles of {scope} travelling or in service for a mission in progress, over N x "
            "observed_duration.",
        ),
    )


class _Tally:
    """The count, exact sum and maximum of a population's values."""

    __slots__ = ("count", "high", "total")

    def __init__(self) -> None:
        self.count = 0
        self.total = _ExactSum()
        self.high = -math.inf

    def add(self, value: float) -> None:
        self.count += 1
        self.total.add(value)
        self.high = max(self.high, value)

    def mean(self) -> float | None:
        return self.total.value() / self.count if self.count else None

    def maximum(self) -> float | None:
        return self.high if self.count else None


class _Mission:
    """What :class:`PlantKPIs` keeps of a confirmed mission until it concludes or is revoked (M-09)."""

    __slots__ = ("confirmed", "kind", "loaded", "service", "started", "unloaded")

    def __init__(self, kind: str | None, confirmed: float) -> None:
        self.kind = kind
        self.confirmed = confirmed
        self.started: float | None = None  # its first start
        self.loaded = _ExactSum()
        self.unloaded = _ExactSum()
        self.service = _ExactSum()


class _Vehicle:
    """What :class:`PlantKPIs` keeps of a vehicle: its fleet, its state, whether it carries a pallet, its mission in
    progress, its started missions, the arc it is travelling and the start of its service (M-09, M-11)."""

    __slots__ = ("arc", "carrying", "current", "fleet", "occupied", "productive", "service_since", "started", "state")

    def __init__(self, fleet: str, state: str, carrying: bool) -> None:
        self.fleet = fleet
        self.state = state
        self.carrying = carrying
        self.current: str | None = None  # the mission in progress: from a start to its give-up or conclusion
        self.started: set[str] = set()  # missions started and not concluded or revoked
        self.arc: tuple[str, str, bool] | None = None
        self.service_since: float | None = None
        self.occupied = False
        self.productive = False


class PlantKPIs(Collector):
    """The plant's KPIs over the observation window (M-01 to M-09, M-11, M-13 to M-15, R-08), keyed
    ``"coordinator/<name>"``.

    The window is :func:`~simulatte.kpi.observation_window`: ``[t_0, t_1)`` after ``plant.run()``, ``[t_0, t_stop]``
    after a failure (R-08); `D` below is its length, the effective duration. With ``D <= 0`` every KPI divided by `D`
    (rates, time-weighted means, ``observed_duration``) and every clipped mean of open activities is absent. A mean
    over no observation is absent and its count is present and 0. The values at "the window's end" are those of the
    state just before it (M-01); after a run that stopped before the warm-up ended they are not observed, and their
    counts are 0. A failure at exactly ``t_0`` gives the window ``[t_0, t_0]`` of length 0: the events at ``t_0`` are in
    it and the counts at its end are reported, while every duration-based KPI is absent. Each KPI's description names
    its population, and the count KPI that gives its size.

    - Run (R-08): ``planned_duration`` (s, ``observation_duration``), ``observed_duration`` (s, `D`).
    - Orders (M-02), over ``O_W``, the orders (``order.issued``) whose deadline is in the window whatever their issue:
      ``orders_due``, ``orders_completed`` (an ``order.completed`` processed, so ``loading_end < t_1``),
      ``orders_incomplete``, ``incomplete_share``; over the completed ones ``lateness_mean``, ``lateness_max`` and
      ``late_share`` (lateness ``max(0, loading_end - deadline)``); over the incomplete ones past their deadline at the
      window's end ``overdue_count``, ``overdue_delay_mean`` and ``overdue_delay_max`` (the window's end less the
      deadline, a minimum delay). After a failure the window's end is ``t_stop``: an order incomplete then is censored
      there (R-08), not treated as incomplete at ``t_1``. Over every order and not ``O_W``,
      ``orders_completed_in_window`` (M-15) counts the orders whose ``loading_end`` is in the window, whatever their
      deadline.
    - Backlog at the window's end (M-03), the issued orders not completed whatever their deadline:
      ``backlog_past_deadline`` (deadline before the end) and ``backlog_not_past_deadline``.
    - Trucks (M-04): yard waits from ``truck.yard_arrived`` to ``truck.admitted``, ``yard_wait_count`` and
      ``yard_wait_mean`` over the waits ended in the window, ``yard_wait_open_count`` and ``yard_wait_open_mean``
      (clipped) over the trucks in the yard at the end; dock stays from ``truck.admitted`` to ``truck.departed``,
      ``dock_stay_count``, ``dock_stay_mean``, ``dock_stay_open_count`` and ``dock_stay_open_mean`` alike.
    - Throughput (M-05): ``truck_throughput`` (departures in the window over `D`) and ``pallet_throughput`` (pallets
      moved into an admitted truck in the window over `D`), not limited to ``O_W``.
    - Docks (M-06): ``dock_utilization``, the docks occupied (admission to departure) over ``N_docks x D``.
    - Racks (M-07), over all rack slots: ``rack_occupancy_mean``, ``rack_occupancy_max``, ``rack_occupancy_relative``
      (the mean over the slots), ``rack_free_mean`` and ``rack_reserved_mean`` (slots reserved for a drop-off). A
      pallet is present in its slot until the ``pallet.moved`` that takes it onto the vehicle, its exit reservation
      notwithstanding, and counts once.
    - Staging areas (M-08): per area ``<area id>:pallets_mean``, ``<area id>:assigned_share`` (from
      ``order.assigned`` to ``area.freed``) and ``<area id>:assigned_empty_share`` (assigned and holding no pallet);
      ``staging_pallets_mean`` the pallets of all areas, ``staging_assigned_share`` and
      ``staging_assigned_empty_share`` the means of the areas' shares.
    - Production lines (M-14, W92): per line ``<line id>:pickup_wait_share``, the time a finished pallet stands on the
      line's stand waiting for its pick-up, from its ``pallet.created`` there to the ``pallet.moved`` that takes it onto
      the vehicle, clipped to the window, over `D` (a stand holds one pallet); ``pickup_wait_share`` the mean of the
      lines' shares, the time summed over the lines over ``N_lines x D``. The time itself is the share times
      ``observed_duration``. A pallet on the stand at the window's end counts up to the end, the failure's instant after
      a failure.
    - Missions (M-09), for ``t`` in ``a``, ``b``, ``c`` (the origin a stand, a rack, a staging area), over the missions
      concluded in the window: ``<t>_missions``, ``<t>_mission_time_mean`` (confirmation to conclusion),
      ``<t>_active_time_mean`` (first start to conclusion), ``<t>_loaded_distance_mean`` and
      ``<t>_unloaded_distance_mean`` (the arcs the vehicle completed while the mission was in progress, by the
      ``loaded`` of their ``agv.move_started``, each of the length of the plant's network, and the distances of the
      mission's ``service.phase`` events, loaded while the pallet is on the vehicle: the travel into a truck is loaded,
      the travel out is not, so the bed counts once per pallet, T-06), ``<t>_service_time_mean`` (the time of the
      vehicle in ``SERVICE`` while the mission was in progress, less the duration of every ``service.phase`` of the
      mission with a positive distance: by the split by mission phase that M-10 as amended by W87 keeps for this
      collector, the travel inside a truck is travel, counted apart from the drop-off, while ``FleetKPIs`` counts it as
      service time; a lift and a descent have no distance and stay service); over the missions started and not
      concluded at the window's end, ``<t>_open_missions`` and ``<t>_open_partial_mean`` (clipped time since the first
      start). A mission that gave up starts again (``mission.started`` once more): its start is its first start, so the
      retry delay is part of its active time and of its open partial time. A revoked mission (``mission.revoked``) is
      dropped.
    - Occupancy (M-11), per fleet key of ``Plant.fleets`` and in total: ``<fleet key>:operational_occupancy`` and
      ``operational_occupancy``, the time of the vehicles with a started mission (from its first start to its
      conclusion or revocation, its waits and its retry delays included) over ``N x D``;
      ``<fleet key>:productive_activity`` and ``productive_activity``, the time of the vehicles travelling or in
      service while a mission is in progress (from a start to its give-up or conclusion), so neither a wait nor a move
      to park, to charge or out of the way, over ``N x D``.
    - Standstill (M-13, W82), at the window's end, both absent when `D` is not positive:
      ``traffic_wait_open_max``, the age of the oldest traffic wait of the plant's vehicles still open
      (``traffic.wait_started`` without its ``traffic.wait_ended``), clipped to the window like every open activity,
      0 when no wait is open; ``time_since_last_mission``, the window's end less the last ``mission.concluded`` of a
      mission of type ``a``, ``b`` or ``c`` in the window, or `D` when none concluded in it (the time is counted from
      the window's start). After a failure the window's end is ``t_stop``. A stuck wait open at the end is not a
      failure (W82): a replication with one is read before it is averaged.

    Attach it before activation (``RuntimeError`` after), through ``Plant.attach_kpis()`` or ``attach(env)``.
    """

    kpis: ClassVar[tuple[KPI, ...]] = (
        *_FIXED,
        *(kpi for t in MISSION_TYPES for kpi in _mission_kpis(t)),
        *_occupancy_kpis("", "the plant"),
    )
    """The KPIs whose names do not depend on the plant; an instance adds those of its areas, fleets and lines."""
    subscribes: ClassVar = (
        OrderIssued,
        OrderCompleted,
        TruckYardArrived,
        TruckAdmitted,
        TruckDeparted,
        OrderAssigned,
        AreaFreed,
        PalletCreated,
        PalletMoved,
        PalletRemoved,
        PositionReserved,
        PositionReleased,
        MissionConfirmed,
        MissionStarted,
        MissionStateChanged,
        MissionRevoked,
        MissionConcluded,
        AgvMoveStarted,
        AgvMoveEnded,
        AgvStateChanged,
        ServicePhase,
        TrafficWaitStarted,
        TrafficWaitEnded,
    )

    def __init__(self, plant: Plant) -> None:
        super().__init__(plant.coordinator)
        # the static description of the plant, read once here
        self._planned = float(exact(plant.config.with_defaults().run.observation_duration))  # ty: ignore[invalid-argument-type]
        self._docks = len(plant.docks)
        self._racks = frozenset(rack.id for rack in plant.racks)
        self._slots = sum(len(rack.positions) for rack in plant.racks)
        self._areas = tuple(area.id for area in plant.areas)
        self._kinds = (
            dict.fromkeys((stand.id for stand in plant.stands), "a")
            | dict.fromkeys((rack.id for rack in plant.racks), "b")
            | dict.fromkeys(self._areas, "c")
        )
        self._fleets = {key: len(fleet.vehicles) for key, fleet in plant.fleets.items()}
        self._vehicles = {
            agv.id: _Vehicle(key, agv.state.name, agv.pallet is not None)
            for key, fleet in plant.fleets.items()
            for agv in fleet.vehicles
        }
        graph = plant.network.graph
        self._lengths = {
            (node.id, target.id): graph.length(node, target)
            for node in graph.nodes
            for target, _ in graph.outgoing(node)
        }
        self._area_ids = frozenset(self._areas)
        self._lines = {line.stand.id: line.id for line in plant.lines}  # stand id -> its line's id (W92)
        rack_positions = [position for rack in plant.racks for position in rack.positions]
        self._values: dict[str, float] = {
            "rack:present": float(sum(p.pallet is not None for p in rack_positions)),
            "rack:reserved": float(sum(p.state is PositionState.RESERVED for p in rack_positions)),
            "docks": 0.0,
        }
        self._values["rack:free"] = self._slots - self._values["rack:present"] - self._values["rack:reserved"]
        for area in plant.areas:
            self._values[f"area:{area.id}:pallets"] = float(len(area.pallets()))
            self._values[f"area:{area.id}:assigned"] = 0.0
            self._values[f"area:{area.id}:empty"] = 0.0
        for line in plant.lines:
            self._values[f"line:{line.id}:waiting"] = float(len(line.stand.pallets()))
        for key in self._fleets:
            self._values[f"occupied:{key}"] = 0.0
            self._values[f"productive:{key}"] = 0.0
        self._signals: dict[str, TimeWeighted] | None = None  # built at activation, with the warm-up
        self._peak = -math.inf  # the most pallets present in the racks over the window, from the values held in it
        self._peak_since = 0.0  # since when the current value of the racks is held in the window
        # orders, trucks and missions
        self._deadlines: dict[str, float] = {}  # order id -> deadline, from order.issued
        self._completed: dict[str, float] = {}  # order id -> loading end, from order.completed
        self._yard: dict[str, float] = {}  # order id -> actual arrival, while its truck is in the yard
        self._stays: dict[str, float] = {}  # truck id -> entry, while it is at its dock
        self._trucks: set[str] = set()  # the trucks admitted
        self._yard_waits = _Tally()
        self._dock_stays = _Tally()
        self._departures = 0
        self._dropped = 0  # pallets moved into trucks in the window
        self._missions: dict[str, _Mission] = {}  # confirmed and not concluded or revoked
        self._concluded = {t: [_Tally() for _ in range(5)] for t in MISSION_TYPES}
        self._last = -math.inf  # the conclusion of the last mission of a type (M-13)
        self._waits: dict[str, float] = {}  # vehicle id -> start of its open traffic wait (M-13)
        # the instance's KPIs, read by attach: the fixed ones, then those of each staging area and each fleet; written
        # to the instance's dictionary, since Collector declares kpis a class variable
        vars(self)["kpis"] = (
            *type(self).kpis,
            *(
                kpi
                for area in self._areas
                for kpi in (
                    _weighted(f"{area}:pallets_mean", "pallets", f"Time-weighted pallets present in {area}."),
                    _weighted(f"{area}:assigned_share", "fraction", f"Share of time {area} is assigned to an order."),
                    _weighted(
                        f"{area}:assigned_empty_share",
                        "fraction",
                        f"Share of time {area} is assigned to an order and holds no pallet.",
                    ),
                )
            ),
            *(kpi for key in self._fleets for kpi in _occupancy_kpis(f"{key}:", f"fleet {key}")),
            *(
                _weighted(
                    f"{line}:pickup_wait_share",
                    "fraction",
                    f"Share of time a finished pallet of {line} stands on its stand waiting for its pick-up (W92).",
                )
                for line in self._lines.values()
            ),
        )

    def attach(self, env: Environment) -> PlantKPIs:
        """Attach the collector to `env` (see :meth:`Collector.attach`); ``RuntimeError`` after activation, when the
        start of the window could already have passed unobserved."""
        if env.activated:
            raise RuntimeError(
                "PlantKPIs.attach: the environment is activated; attach the plant's KPIs before activation"
            )
        super().attach(env)
        return self

    def on_activate(self) -> None:
        start = self.window.start
        self._signals = {name: TimeWeighted(start, value) for name, value in self._values.items()}
        self._peak_since = start

    # Signals

    def _set(self, name: str, t: float, value: float) -> None:
        """The signal `name` takes `value` at `t`."""
        values = self._values
        if values[name] == value:
            return
        if name == "rack:present" and self._signals is not None and t > self._peak_since:
            self._peak = max(self._peak, values[name])  # the old value was held in the window up to t
            self._peak_since = t
        values[name] = value
        if self._signals is not None:
            self._signals[name].update(t, value)

    def _add(self, name: str, t: float, change: float) -> None:
        self._set(name, t, self._values[name] + change)

    def _holder_changed(self, holder: str, t: float, change: int) -> None:
        """The holder `holder` gained (1) or lost (-1) a pallet at `t`."""
        if holder in self._racks:
            self._add("rack:present", t, change)
            self._add("rack:free", t, -change)
        elif holder in self._area_ids:
            self._add(f"area:{holder}:pallets", t, change)
            self._area_empty(holder, t)
        elif holder in self._lines:
            self._add(f"line:{self._lines[holder]}:waiting", t, change)

    def _area_empty(self, area: str, t: float) -> None:
        values = self._values
        empty = values[f"area:{area}:assigned"] == 1.0 and values[f"area:{area}:pallets"] == 0.0
        self._set(f"area:{area}:empty", t, float(empty))

    def _refresh(self, agv: _Vehicle, t: float) -> None:
        """Bring the vehicle's occupancy flags (M-11) up to date at `t`."""
        occupied = bool(agv.started)
        productive = agv.current is not None and agv.state in _TRAVEL_OR_SERVICE
        if occupied != agv.occupied:
            agv.occupied = occupied
            self._add(f"occupied:{agv.fleet}", t, 1.0 if occupied else -1.0)
        if productive != agv.productive:
            agv.productive = productive
            self._add(f"productive:{agv.fleet}", t, 1.0 if productive else -1.0)

    # Events

    def on_event(self, event: Event) -> None:
        if isinstance(event, (OrderIssued, OrderCompleted, TruckYardArrived, TruckAdmitted, TruckDeparted)):
            self._order_event(event)
        elif isinstance(event, (OrderAssigned, AreaFreed)):
            self._set(f"area:{event.area}:assigned", event.t, 1.0 if isinstance(event, OrderAssigned) else 0.0)
            self._area_empty(event.area, event.t)
        elif isinstance(event, (PalletCreated, PalletMoved, PalletRemoved, PositionReserved, PositionReleased)):
            self._pallet_event(event)
        else:  # every other subscribed event names its vehicle
            vehicle = self._vehicles.get(getattr(event, "agv", ""))
            if vehicle is not None:
                self._vehicle_event(event, vehicle)

    def _order_event(
        self, event: OrderIssued | OrderCompleted | TruckYardArrived | TruckAdmitted | TruckDeparted
    ) -> None:
        t, warm = event.t, event.t >= self.env.warmup
        if isinstance(event, OrderIssued):
            self._deadlines[event.order] = event.deadline
        elif isinstance(event, OrderCompleted):
            self._completed[event.order] = event.loading_end
        elif isinstance(event, TruckYardArrived):
            self._yard[event.order] = t
        elif isinstance(event, TruckAdmitted):
            arrival = self._yard.pop(event.order, None)
            if arrival is not None and warm:
                self._yard_waits.add(t - arrival)
            self._stays[event.truck] = t
            self._trucks.add(event.truck)
            self._add("docks", t, 1.0)
        else:
            entry = self._stays.pop(event.truck, None)
            if entry is None:  # a truck the plant did not admit
                return
            if warm:
                self._dock_stays.add(t - entry)
                self._departures += 1
            self._add("docks", t, -1.0)

    def _pallet_event(
        self, event: PalletCreated | PalletMoved | PalletRemoved | PositionReserved | PositionReleased
    ) -> None:
        t = event.t
        if isinstance(event, PalletMoved):
            source, target = event.source, event.target
            vehicles = self._vehicles
            if target in vehicles:
                vehicles[target].carrying = True
            if source in vehicles:
                vehicles[source].carrying = False
            self._holder_changed(_holder_of(source), t, -1)
            holder = _holder_of(target)
            self._holder_changed(holder, t, 1)
            if holder in self._trucks and t >= self.env.warmup:
                self._dropped += 1
        elif isinstance(event, (PalletCreated, PalletRemoved)):
            self._holder_changed(event.holder, t, 1 if isinstance(event, PalletCreated) else -1)
        elif not event.exit and event.holder in self._racks:  # a reservation for a drop-off
            change = 1.0 if isinstance(event, PositionReserved) else -1.0
            self._add("rack:reserved", t, change)
            self._add("rack:free", t, -change)

    def _vehicle_event(self, event: Event, agv: _Vehicle) -> None:
        t = event.t
        if isinstance(event, AgvStateChanged):
            self._close_service(agv, t)
            agv.state = event.state
            if event.state == _SERVICE and agv.current is not None:
                agv.service_since = t
        elif isinstance(event, AgvMoveStarted):
            agv.arc = (event.from_node, event.to_node, event.loaded)
        elif isinstance(event, AgvMoveEnded):
            arc, agv.arc = agv.arc, None
            if arc is not None and agv.current is not None and event.node == arc[1]:  # the arc travelled
                mission = self._missions[agv.current]
                (mission.loaded if arc[2] else mission.unloaded).add(self._lengths[arc[0], arc[1]])
        elif isinstance(event, TrafficWaitStarted):
            self._waits[event.agv] = t
        elif isinstance(event, TrafficWaitEnded):
            self._waits.pop(event.agv, None)
        elif isinstance(event, ServicePhase):
            if event.distance:  # a travel inside the holder: travel, not service (M-10 as amended by W87)
                mission = self._missions[event.mission]
                (mission.loaded if agv.carrying else mission.unloaded).add(event.distance)
                mission.service.add(-event.duration)
        else:
            self._mission_event(event, agv)
        self._refresh(agv, t)

    def _close_service(self, agv: _Vehicle, t: float) -> None:
        since, agv.service_since = agv.service_since, None
        if since is not None and agv.current is not None:
            self._missions[agv.current].service.add(t - since)

    def _mission_event(self, event: Event, agv: _Vehicle) -> None:
        t = event.t
        if isinstance(event, MissionConfirmed):
            self._missions[event.mission] = _Mission(self._kinds.get(_holder_of(event.origin)), t)
        elif isinstance(event, MissionStarted):
            mission = self._missions[event.mission]
            if mission.started is None:  # the first start (a mission that gave up starts again)
                mission.started = t
            agv.current = event.mission
            agv.started.add(event.mission)
        elif isinstance(event, MissionStateChanged):
            if event.reason == "gave_up":  # back in the queue: no longer in progress until it starts again
                agv.current = None
        elif isinstance(event, MissionRevoked):
            del self._missions[event.mission]
            agv.started.discard(event.mission)
        else:
            assert isinstance(event, MissionConcluded)
            self._close_service(agv, t)
            mission = self._missions.pop(event.mission)
            agv.current = None
            agv.started.discard(event.mission)
            if mission.kind is not None:
                self._last = t
            if mission.kind is not None and t >= self.env.warmup:
                started = mission.started
                assert started is not None  # a concluded mission started
                tallies = self._concluded[mission.kind]
                for tally, value in zip(
                    tallies,
                    (
                        t - mission.confirmed,
                        t - started,
                        mission.loaded.value(),
                        mission.unloaded.value(),
                        mission.service.value(),
                    ),
                    strict=True,
                ):
                    tally.add(value)

    # Scalars

    def scalar_values(self) -> Mapping[str, float | None]:
        window = self.window
        start, end, length = window.start, window.end, window.length
        timed = length > 0
        reached = timed or window.closed  # the run reached the window: the state at its end is observed
        values: dict[str, float | None] = {
            "planned_duration": self._planned,
            "observed_duration": length if timed else None,
        }
        values |= self._orders(window, reached)
        values |= {
            "yard_wait_count": float(self._yard_waits.count),
            "yard_wait_mean": self._yard_waits.mean(),
            "dock_stay_count": float(self._dock_stays.count),
            "dock_stay_mean": self._dock_stays.mean(),
            "truck_throughput": self._departures / length if timed else None,
            "pallet_throughput": self._dropped / length if timed else None,
        }
        for name, opened in (("yard_wait", self._yard.values()), ("dock_stay", self._stays.values())):
            clipped = [max(0.0, end - max(since, start)) for since in opened] if reached else []
            values[f"{name}_open_count"] = float(len(clipped))
            values[f"{name}_open_mean"] = math.fsum(clipped) / len(clipped) if clipped and timed else None
        for t, tallies in self._concluded.items():
            values[f"{t}_missions"] = float(tallies[0].count)
            for suffix, tally in zip(
                ("mission_time", "active_time", "loaded_distance", "unloaded_distance", "service_time"),
                tallies,
                strict=True,
            ):
                values[f"{t}_{suffix}_mean"] = tally.mean()
            opened = [m.started for m in self._missions.values() if m.kind == t and m.started is not None]
            clipped = [max(0.0, end - max(since, start)) for since in opened] if reached else []
            values[f"{t}_open_missions"] = float(len(clipped))
            values[f"{t}_open_partial_mean"] = math.fsum(clipped) / len(clipped) if clipped and timed else None
        if timed:
            values |= self._weighted(start, end)
            values["traffic_wait_open_max"] = max(
                (max(0.0, end - max(since, start)) for since in self._waits.values()), default=0.0
            )
            values["time_since_last_mission"] = end - max(self._last, start)
        return values

    def _orders(self, window: Window, reached: bool) -> dict[str, float | None]:
        """M-02 over ``O_W`` and M-03 at the window's end."""
        end = window.end
        completed = self._completed
        lateness, overdue = _Tally(), _Tally()
        due = late = 0
        incomplete: list[float] = []
        finished = sum(loading_end in window for loading_end in completed.values())  # M-15
        for order, deadline in self._deadlines.items():
            if deadline not in window:
                continue
            due += 1
            loading_end = completed.get(order)
            if loading_end is None:
                incomplete.append(deadline)
            else:
                lateness.add(max(0.0, loading_end - deadline))
                late += loading_end > deadline
        for delay in [end - deadline for deadline in incomplete if deadline < end]:  # past the deadline at the end
            overdue.add(delay)
        backlog = [deadline for order, deadline in self._deadlines.items() if order not in completed] if reached else []
        past = sum(deadline < end for deadline in backlog)
        return {
            "orders_due": float(due),
            "orders_completed": float(lateness.count),
            "orders_incomplete": float(due - lateness.count),
            "orders_completed_in_window": float(finished),
            "incomplete_share": (due - lateness.count) / due if due else None,
            "lateness_mean": lateness.mean(),
            "lateness_max": lateness.maximum(),
            "late_share": late / lateness.count if lateness.count else None,
            "overdue_count": float(overdue.count),
            "overdue_delay_mean": overdue.mean(),
            "overdue_delay_max": overdue.maximum(),
            "backlog_past_deadline": float(past),
            "backlog_not_past_deadline": float(len(backlog) - past),
        }

    def _weighted(self, start: float, end: float) -> dict[str, float | None]:
        """The time-weighted KPIs over a window of positive length ``[start, end)``."""
        signals = self._signals
        assert signals is not None  # activated: a window of positive length
        means: dict[str, float] = {}
        for name, signal in signals.items():
            mean = signal.mean(start, end)
            assert mean is not None  # a window of positive length
            means[name] = mean
        present = means["rack:present"]
        peak = self._peak if end <= self._peak_since else max(self._peak, self._values["rack:present"])
        values: dict[str, float | None] = {
            "dock_utilization": means["docks"] / self._docks,
            "rack_occupancy_mean": present,
            "rack_occupancy_max": peak,
            "rack_occupancy_relative": present / self._slots,
            "rack_free_mean": means["rack:free"],
            "rack_reserved_mean": means["rack:reserved"],
        }
        shares, empties = [], []
        for area in self._areas:
            share, empty = means[f"area:{area}:assigned"], means[f"area:{area}:empty"]
            values[f"{area}:pallets_mean"] = means[f"area:{area}:pallets"]
            values[f"{area}:assigned_share"] = share
            values[f"{area}:assigned_empty_share"] = empty
            shares.append(share)
            empties.append(empty)
        values["staging_pallets_mean"] = math.fsum(means[f"area:{area}:pallets"] for area in self._areas)
        values["staging_assigned_share"] = math.fsum(shares) / len(shares)
        values["staging_assigned_empty_share"] = math.fsum(empties) / len(empties)
        waits = []
        for line in self._lines.values():
            waits.append(means[f"line:{line}:waiting"])
            values[f"{line}:pickup_wait_share"] = waits[-1]
        values["pickup_wait_share"] = math.fsum(waits) / len(waits)
        occupied, productive = [], []
        for key, size in self._fleets.items():
            occupied.append(means[f"occupied:{key}"])
            productive.append(means[f"productive:{key}"])
            values[f"{key}:operational_occupancy"] = occupied[-1] / size
            values[f"{key}:productive_activity"] = productive[-1] / size
        vehicles = sum(self._fleets.values())
        values["operational_occupancy"] = math.fsum(occupied) / vehicles
        values["productive_activity"] = math.fsum(productive) / vehicles
        return values


@dataclass(frozen=True)
class PlantCollectors:
    """The collectors :meth:`Plant.attach_kpis <simulatte.intralogistics.plant.builder.Plant.attach_kpis>` attached:
    the plant's (:class:`PlantKPIs`), and plan 1's ``FleetKPIs`` (M-10, M-12's charges and energy) and ``TrafficKPIs``
    (M-12's waits, stuck waits and deadlocks, ``deadlocks_resolved`` and ``deadlocks_unresolved``) of each fleet, by its
    key of ``Plant.fleets``."""

    plant: PlantKPIs
    fleets: Mapping[str, FleetKPIs]
    traffic: Mapping[str, TrafficKPIs]
