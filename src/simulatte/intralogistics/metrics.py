"""Built-in fleet collectors on the event bus (spec §12.3, D52; design §6.6, the generic part).

- :class:`FleetKPIs`: window-aware KPIs of a :class:`~simulatte.intralogistics.fleet.Fleet`: the vehicles' time by
  exclusive state, utilization, missions, throughput, mission times and distances, the wait of transport requests,
  energy and charges.
- :class:`TrafficKPIs`: blocked time, waits, deadlocks, reroutes, make-way moves and give-ups of a fleet (traffic spec
  §11.4).
- :class:`FleetTimeSeries`: fleet utilization, open requests, cumulative missions and the fill of every buffer over
  time (``fleet_utilization_ts``, ``open_requests_ts``, ``throughput_ts``, ``buffer_fill_ts``) with ``plot_*``
  helpers.
- :class:`OrderEMACollector`: exponential moving averages of the orders of a 0.18.0 ``FleetCoordinator``, which
  attaches one by default; it goes with that class.

The collectors of a fleet are bound to it (their scope), take only the events of its vehicles and of the missions
those vehicles carry out, and are attached with ``collector.attach(env)``; ``env.collectors`` lists the attached ones.
Collectors are observers (spec §13): they read simulation objects only through pure getters, never touch vehicle
state, never schedule SimPy events and never draw random numbers, so attaching them leaves the run unchanged. Every sum
of floats is exactly rounded (``math.fsum``, W53).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, ClassVar, cast

from simulatte._optional import import_optional

from simulatte.intralogistics.agv import BUSY_STATES, AGVState
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveEnded,
    AgvMoveStarted,
    AgvRouted,
    AgvStateChanged,
    ChargingStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    MissionStarted,
    MissionStateChanged,
    OrderStatusChanged,
    PalletCreated,
    PalletMoved,
    PalletRemoved,
    RequestClosed,
    RequestOpened,
    ServicePhase,
    TrafficDeadlock,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.pallet import Holder
from simulatte.kpi import KPI, Collector, TimeWeighted, _ExactSum

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Mapping

    from simulatte.events import Event
    from simulatte.intralogistics.coordinator import Coordinator
    from simulatte.intralogistics.fleet import Fleet, FleetCoordinator
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.order import TransferOrder

__all__ = ["FleetKPIs", "FleetTimeSeries", "OrderEMACollector", "TrafficKPIs"]

_UTILIZED: frozenset[str] = frozenset(state.name for state in BUSY_STATES)
"""Names of the vehicle states that count as utilized (``AGV.utilization``)."""

_STATES: tuple[str, ...] = tuple(state.name for state in AGVState)
"""Names of the eight exclusive vehicle states, in declaration order."""


def _own_order(collector: Collector, event: OrderStatusChanged) -> TransferOrder | None:
    """The order of `event` when it belongs to the collector's fleet (its ``fleet`` owner field), else None."""
    order: TransferOrder = collector.env.entities.get(event.order)  # ty: ignore[invalid-assignment]  # an order id
    return order if order.fleet_id == collector._scope_id else None


# ---------------------------------------------------------------------------------------------------------
# Exponential moving averages
# ---------------------------------------------------------------------------------------------------------


class OrderEMACollector(Collector):
    """Exponential moving averages (EMA) of the orders a fleet delivers, updated when an order is delivered.

    - ``ema_fulfillment_time``: time from order creation to delivery.
    - ``ema_dispatch_delay``: time from creation to the (last) dispatch.
    - ``ema_travel_time_empty``: time from the dispatch to the pickup.
    - ``ema_travel_time_loaded``: time from the pickup to the delivery.
    - ``ema_late_orders``: share of orders delivered after their due date (orders without one are on time).

    Each is None until the first delivery, which seeds it; then it moves by ``alpha * (value - ema)`` per order.
    The update runs at ``order.status_changed`` with reason ``delivered``. The averages are not window KPIs: they
    include orders delivered during the warm-up and are not part of
    :meth:`~simulatte.environment.Environment.fingerprint`; :class:`FleetKPIs` has the windowed results.

    Example:
        A fleet coordinator attaches one by default; set its ``ema_alpha`` or attach your own::

            coordinator = FleetCoordinator(..., default_metrics=False)
            metrics = OrderEMACollector(coordinator, alpha=0.05).attach(env)
            env.run(until=1000)
            print(metrics.ema_fulfillment_time)
    """

    subscribes: ClassVar = (OrderStatusChanged,)

    def __init__(self, fleet: FleetCoordinator, alpha: float = 0.01) -> None:
        super().__init__(fleet)
        self.alpha = alpha
        """Smoothing factor in ``(0, 1]``."""
        self.ema_fulfillment_time: float | None = None
        self.ema_dispatch_delay: float | None = None
        self.ema_travel_time_empty: float | None = None
        self.ema_travel_time_loaded: float | None = None
        self.ema_late_orders: float | None = None

    def _update(self, current: float | None, value: float) -> float:
        return value if current is None else current + self.alpha * (value - current)

    def on_event(self, event: OrderStatusChanged) -> None:  # ty: ignore[incompatible-method-override]  # subscribes to it only
        if event.reason != "delivered":
            return
        order = _own_order(self, event)
        if order is None:
            return
        created, dispatched, picked, delivered = (
            order.created_at,
            order.dispatched_at,
            order.picked_at,
            order.delivered_at,
        )
        # A delivery always follows a dispatch and a pickup.
        assert dispatched is not None and picked is not None and delivered is not None
        due = order.due_date
        update = self._update
        self.ema_fulfillment_time = update(self.ema_fulfillment_time, delivered - created)
        self.ema_dispatch_delay = update(self.ema_dispatch_delay, dispatched - created)
        self.ema_travel_time_empty = update(self.ema_travel_time_empty, picked - dispatched)
        self.ema_travel_time_loaded = update(self.ema_travel_time_loaded, delivered - picked)
        self.ema_late_orders = update(self.ema_late_orders, 1.0 if due is not None and delivered > due else 0.0)


# ---------------------------------------------------------------------------------------------------------
# Fleet time series
# ---------------------------------------------------------------------------------------------------------


class _AgvClock:
    """Time spent by one vehicle in each state, accumulated from ``agv.state_changed`` events."""

    __slots__ = ("durations", "entered_at", "state")

    def __init__(self, durations: dict[str, float], state: str, entered_at: float) -> None:
        self.durations = durations
        self.state = state
        self.entered_at = entered_at

    def utilization(self, now: float) -> float:
        """Share of the vehicle's time spent in utilized states up to `now`, as ``AGV.utilization`` computes it."""
        durations = dict(self.durations)
        durations[self.state] += now - self.entered_at
        total = math.fsum(durations.values())
        if total == 0:
            return 0.0
        return math.fsum(durations[state] for state in _UTILIZED) / total


def _holder_of(position: str) -> str:
    """The holder id of a position id ``"<holder id>/<index>"``: everything before the last ``/`` (empty for an id
    without one, such as a vehicle's)."""
    return position.rpartition("/")[0]


class FleetTimeSeries(Collector):
    """Fleet utilization, open requests, missions and buffer fill over time, as ``(time, value)`` lists.

    - ``fleet_utilization_ts``: at each ``agv.state_changed`` of a vehicle of the fleet, the mean over its vehicles of
      the share of their lifetime spent in a busy state (``BUSY_STATES``: what ``AGV.utilization`` returns). The state
      durations are accumulated from the events, starting from the vehicles' accounting when the collector is created;
      the vehicles are not read afterwards.
    - ``open_requests_ts``: at each ``request.opened`` and ``request.closed``, the number of open transport requests of
      the fleet's coordinator after the change (requests belong to the coordinator, not to one fleet); empty for a
      fleet without a coordinator.
    - ``throughput_ts``: missions of the fleet concluded so far, starting with ``(0.0, 0)``, at each conclusion.
    - ``buffer_fill_ts``: per live entity of kind ``buffer`` of the environment, by id, the pallets it holds: one point
      at activation, then one at each ``pallet.created``, ``pallet.moved`` and ``pallet.removed`` that changes it (a
      buffer made after activation starts at its first such event).

    Create and attach it before the run. Example::

        series = FleetTimeSeries(fleet).attach(env)
        env.run(until=1000)
        series.plot_fleet_utilization()
    """

    subscribes: ClassVar = (
        AgvStateChanged,
        MissionConcluded,
        RequestOpened,
        RequestClosed,
        PalletCreated,
        PalletMoved,
        PalletRemoved,
    )

    def __init__(self, fleet: Fleet) -> None:
        super().__init__(fleet)
        self._fleet = fleet
        self._clocks = {
            agv.id: _AgvClock(
                {state.name: duration for state, duration in agv.state_durations.items()},
                agv.state.name,
                agv._state_entered_at,
            )
            for agv in fleet.vehicles
        }
        self._fills: dict[str, int] | None = None  # pallets per buffer id, from activation
        self._open_requests: int | None = None  # the coordinator's open requests, from the first request event
        self.fleet_utilization_ts: list[tuple[float, float]] = []
        self.open_requests_ts: list[tuple[float, int]] = []
        self.throughput_ts: list[tuple[float, int]] = [(0.0, 0)]
        self.buffer_fill_ts: dict[str, list[tuple[float, int]]] = {}

    def on_activate(self) -> None:
        env = self.env
        now = float(env.now)
        fills: dict[str, int] = {}
        for entity in env.entities.live():
            if isinstance(entity, Holder) and env.entities.kind_of(entity.id) == "buffer":
                fills[entity.id] = count = len(entity.pallets())
                self.buffer_fill_ts[entity.id] = [(now, count)]
        self._fills = fills

    def on_event(self, event: Event) -> None:
        if isinstance(event, AgvStateChanged):
            self._state_changed(event)
        elif isinstance(event, MissionConcluded):
            if event.agv in self._clocks:
                self.throughput_ts.append((event.t, self.throughput_ts[-1][1] + 1))
        elif isinstance(event, (RequestOpened, RequestClosed)):
            self._request_event(event)
        elif isinstance(event, PalletMoved):
            self._fill(_holder_of(event.source), -1, event.t)
            self._fill(_holder_of(event.target), 1, event.t)
        else:
            assert isinstance(event, (PalletCreated, PalletRemoved))
            self._fill(event.holder, 1 if isinstance(event, PalletCreated) else -1, event.t)

    def _request_event(self, event: RequestOpened | RequestClosed) -> None:
        """The coordinator's count of open requests after `event`: read once, at the first request event the
        collector sees, then kept from the events."""
        count = self._open_requests
        if count is None:
            coordinator = cast("Coordinator | None", self._fleet.coordinator)
            if coordinator is None:
                return
            count = len(coordinator.requests)
        else:
            count += 1 if isinstance(event, RequestOpened) else -1
        self._open_requests = count
        self.open_requests_ts.append((event.t, count))

    def _fill(self, holder: str, change: int, t: float) -> None:
        """The buffer `holder` gained (1) or lost (-1) a pallet at `t`; nothing for another holder or a vehicle, or
        before activation (the counts are read then)."""
        fills = self._fills
        if fills is None or not holder:
            return
        count = fills.get(holder)
        if count is None:  # a holder seen for the first time: a buffer made after activation, or not a buffer
            entities = self.env.entities
            buffer = entities.get(holder) if entities.kind_of(holder) == "buffer" else None
            if not isinstance(buffer, Holder):
                return
            count = len(buffer.pallets())  # after the change the event reports
        else:
            count += change
        fills[holder] = count
        self.buffer_fill_ts.setdefault(holder, []).append((t, count))

    def _state_changed(self, event: AgvStateChanged) -> None:
        clocks = self._clocks
        clock = clocks.get(event.agv)
        if clock is None:  # a vehicle of another fleet
            return
        now = event.t
        clock.durations[event.previous] += now - clock.entered_at
        clock.state = event.state
        clock.entered_at = now
        mean = math.fsum(c.utilization(now) for c in clocks.values()) / len(clocks)
        self.fleet_utilization_ts.append((now, mean))

    def plot_fleet_utilization(self) -> None:  # pragma: no cover
        """Step plot of the fleet utilization over time (nothing without data)."""
        import_optional("matplotlib.pyplot", "plot")
        import matplotlib.pyplot as plt

        if not self.fleet_utilization_ts:
            return
        times, utils = zip(*self.fleet_utilization_ts, strict=True)
        plt.step(times, utils, where="post")
        plt.xlabel("Time")
        plt.ylabel("Fleet Utilization")
        plt.title("Fleet Utilization Over Time")
        plt.show()

    def plot_open_requests(self) -> None:  # pragma: no cover
        """Step plot of the open transport requests over time (nothing without data)."""
        import_optional("matplotlib.pyplot", "plot")
        import matplotlib.pyplot as plt

        if not self.open_requests_ts:
            return
        times, counts = zip(*self.open_requests_ts, strict=True)
        plt.step(times, counts, where="post")
        plt.xlabel("Time")
        plt.ylabel("Open Requests")
        plt.title("Open Transport Requests Over Time")
        plt.show()

    def plot_throughput(self) -> None:  # pragma: no cover
        """Step plot of the cumulative concluded missions over time."""
        import_optional("matplotlib.pyplot", "plot")
        import matplotlib.pyplot as plt

        times, counts = zip(*self.throughput_ts, strict=True)
        plt.step(times, counts, where="post")
        plt.xlabel("Time")
        plt.ylabel("Cumulative Missions")
        plt.title("Throughput Over Time")
        plt.show()

    def plot_buffer_fill(self) -> None:  # pragma: no cover
        """Step plot of the pallets held by each buffer over time (nothing without data)."""
        import_optional("matplotlib.pyplot", "plot")
        import matplotlib.pyplot as plt

        if not self.buffer_fill_ts:
            return
        for buffer, points in self.buffer_fill_ts.items():
            times, counts = zip(*points, strict=True)
            plt.step(times, counts, where="post", label=buffer)
        plt.xlabel("Time")
        plt.ylabel("Pallets")
        plt.title("Buffer Fill Over Time")
        plt.legend()
        plt.show()


# ---------------------------------------------------------------------------------------------------------
# Window-aware KPIs
# ---------------------------------------------------------------------------------------------------------


def _mission_kpi(name: str, unit: str, description: str) -> KPI:
    return KPI(name, unit=unit, observation="mission", cohort="completed_in_window", description=description)


def _time_weighted_kpi(name: str, unit: str, description: str) -> KPI:
    return KPI(
        name,
        unit=unit,
        observation="time_weighted",
        cohort="all",
        aggregation="time_weighted_mean",
        clip="window",
        description=description,
    )


def _count_kpi(name: str, description: str, observation: str = "event") -> KPI:
    return KPI(
        name,
        unit="count",
        observation=observation,
        cohort="completed_in_window",
        aggregation="count",
        description=description,
    )


def _energy_kpi(name: str, description: str) -> KPI:
    return KPI(
        name,
        unit="energy",
        observation="event",
        cohort="completed_in_window",
        aggregation="sum",
        description=description,
    )


class _Run:
    """What :class:`FleetKPIs` keeps of one mission of the fleet until it concludes or is revoked."""

    __slots__ = ("confirmed", "distances", "on_board", "started")

    def __init__(self, confirmed: float) -> None:
        self.confirmed = confirmed
        self.started: float | None = None  # its first start
        self.on_board: float | None = None  # the pallet on its vehicle
        self.distances: list[float] = []


class FleetKPIs(Collector):
    """Window-aware KPIs of a fleet (spec §12.1-§12.3, design §6.6), keyed ``"<fleet id>/<name>"``.

    Time-weighted KPIs are means over the observation window of a signal that changes with the events, clipped at the
    window boundaries, starting from the vehicles' states at activation:

    - ``time_idle``, ``time_unloaded_travel``, ``time_loaded_travel``, ``time_service``, ``time_traffic_wait``,
      ``time_operational_wait``, ``time_charging_wait``, ``time_charging``: the share of the fleet's vehicles in the
      state (``agv.state_changed``); over a non-empty window the eight sum to 1;
    - ``utilization``: the share in a busy state (``BUSY_STATES``).

    Mission KPIs are over the missions of the fleet's vehicles concluded in the window (``mission.concluded`` at or
    after the warm-up); a mission still in progress at the end, or revoked, is not counted:

    - ``missions``: their number; ``throughput``: that number divided by the window length;
    - ``mission_time``: mean time from the confirmation (``mission.confirmed``) to the conclusion;
    - ``empty_leg_time``: mean time from its first ``mission.started`` to its pallet on the vehicle (the
      ``pallet.moved`` onto it);
    - ``loaded_leg_time``: mean time from the pallet on the vehicle to the conclusion;
    - ``mission_distance``: mean distance: the travelled length of every arc the vehicle ended (``agv.move_ended`` at
      the end of the arc of its ``agv.move_started``) while the mission was in progress (from a start to the
      conclusion or a give-up), plus the distance of every ``service.phase`` of the mission, so that a distance inside a
      holder (a truck's bed) is counted once.

    ``request_wait`` is the mean time from ``request.opened`` to its ``request.closed`` with a mission of a vehicle of
    the fleet, over the requests so closed in the window; a request whose mission is later revoked (``mission.revoked``)
    is dropped and counted nowhere. Energy and charges, of the events at or after the warm-up:

    - ``energy_consumed`` and ``energy_charged``: the sums of the falls and of the rises of the vehicles' battery
      levels, each from the vehicle's level before, starting from the levels at activation: the changes the events
      report (``agv.move_ended``, ``agv.battery_changed``), and at the window's end the fall from each vehicle's last
      reported level to its level now (``AGV.battery_level_now``, a pure read), the idle power not yet accounted (spec
      §9.5). A change is counted whole at the event that reports it, so the first event at or after the warm-up carries
      the change since the vehicle's previous event, part of which may precede the warm-up; for a vehicle whose last
      report precedes the warm-up, the fall read at the window's end is clipped to the idle power of the window
      (``idle_power`` times its length); a charge still running at the window's end adds nothing to ``energy_charged``,
      since the level rises when the charge ends;
    - ``charges``: the ``charging.started`` events of the fleet's vehicles.

    A KPI without observations, or over an empty window, is left out of :meth:`scalars`; ``missions``, ``charges`` and
    the energies are 0 over a non-empty window without one (the energies only for a fleet with a battery). Attach the
    collector before the run. A run that ends with a :class:`~simulatte.failures.RunFailure` reports its KPIs over the
    window up to the failure (W58).
    """

    kpis: ClassVar = (
        *(
            _time_weighted_kpi(f"time_{name.lower()}", "fraction", f"Mean share of the vehicles in {name}.")
            for name in _STATES
        ),
        _time_weighted_kpi("utilization", "fraction", "Mean share of the vehicles in a busy state."),
        _count_kpi("missions", "Missions concluded in the window.", observation="mission"),
        KPI(
            "throughput",
            unit="missions/time",
            observation="mission",
            aggregation="rate",
            description="Missions concluded in the window per unit of time.",
        ),
        _mission_kpi("mission_time", "time", "Mean time from a mission's confirmation to its conclusion."),
        _mission_kpi("empty_leg_time", "time", "Mean time from a mission's first start to its pallet on board."),
        _mission_kpi("loaded_leg_time", "time", "Mean time from a mission's pallet on board to its conclusion."),
        _mission_kpi("mission_distance", "distance", "Mean distance travelled for a mission, inside holders included."),
        KPI(
            "request_wait",
            unit="time",
            observation="request",
            cohort="completed_in_window",
            description="Mean time from a transport request's opening to its closing with a mission of the fleet.",
        ),
        _energy_kpi("energy_consumed", "Energy the vehicles' batteries lost."),
        _energy_kpi("energy_charged", "Energy the vehicles' batteries gained."),
        _count_kpi("charges", "Charges started."),
    )
    subscribes: ClassVar = (
        AgvStateChanged,
        AgvMoveStarted,
        AgvMoveEnded,
        AgvBatteryChanged,
        ChargingStarted,
        MissionConfirmed,
        MissionStarted,
        MissionStateChanged,
        MissionRevoked,
        MissionConcluded,
        PalletMoved,
        ServicePhase,
        RequestOpened,
        RequestClosed,
    )

    def __init__(self, fleet: Fleet) -> None:
        super().__init__(fleet)
        self._fleet = fleet
        self._agvs = frozenset(agv.id for agv in fleet.vehicles)
        self._states: dict[str, TimeWeighted] | None = None  # built at activation, with the warm-up
        self._busy: TimeWeighted | None = None
        self._levels: dict[str, float] | None = None  # each vehicle's last reported level, from activation
        self._reported: dict[str, float] = {}  # each vehicle's time of that report
        self._consumed = _ExactSum()
        self._charged = _ExactSum()
        self._concluded = 0
        self._charges = 0
        self._runs: dict[str, _Run] = {}  # the fleet's missions, confirmed and not yet concluded or revoked
        self._current: dict[str, str] = {}  # vehicle id -> its mission in progress
        self._arcs: dict[str, tuple[str, str]] = {}  # vehicle id -> the arc of its move in progress
        self._nodes: dict[str, Node] | None = None  # the fleet graph's nodes by id, read at the first arc
        self._opened: dict[str, float] = {}  # request id -> its opening time
        self._waits: dict[str, float] = {}  # mission id -> the wait of the request it closed in the window, until the
        # mission concludes; then the wait is in the sum below, as no revocation can drop it any more
        self._settled_waits = _ExactSum()
        self._settled = 0

    def on_activate(self) -> None:
        start = self.window.start
        vehicles = self._fleet.vehicles
        counts = dict.fromkeys(_STATES, 0)
        for agv in vehicles:
            counts[agv.state.name] += 1
        self._states = {name: TimeWeighted(start, count) for name, count in counts.items()}
        self._busy = TimeWeighted(start, sum(counts[name] for name in _UTILIZED))
        self._levels = {agv.id: agv.battery.level for agv in vehicles if agv.battery is not None}
        now = float(self.env.now)
        self._reported = dict.fromkeys(self._levels, now)

    def on_event(self, event: Event) -> None:
        if isinstance(event, RequestOpened):
            self._opened[event.request] = event.t
        elif isinstance(event, RequestClosed):
            self._request_closed(event)
        elif isinstance(event, ServicePhase):
            run = self._runs.get(event.mission)
            if run is not None and event.distance:
                run.distances.append(event.distance)
        elif isinstance(event, PalletMoved):
            mission = self._current.get(event.target)  # onto a vehicle of the fleet: the pick-up of its mission
            run = None if mission is None else self._runs.get(mission)
            if run is not None and run.on_board is None:
                run.on_board = event.t
        elif getattr(event, "agv", None) in self._agvs:  # every other subscribed event names its vehicle
            self._vehicle_event(event)

    def _vehicle_event(self, event: Event) -> None:
        if isinstance(event, AgvMoveStarted):
            self._arcs[event.agv] = (event.from_node, event.to_node)
        elif isinstance(event, AgvMoveEnded):
            arc = self._arcs.pop(event.agv, None)
            mission = self._current.get(event.agv)
            run = None if mission is None else self._runs.get(mission)
            if arc is not None and run is not None and event.node == arc[1]:  # ended at the arc's end: travelled
                run.distances.append(self._length(*arc))
            if event.battery is not None:
                self._level(event.agv, event.battery, event.t)
        elif isinstance(event, AgvBatteryChanged):
            self._level(event.agv, event.battery, event.t)
        elif isinstance(event, AgvStateChanged):
            self._state_changed(event)
        elif isinstance(event, ChargingStarted):
            if event.t >= self.env.warmup:
                self._charges += 1
        else:
            self._mission_event(event)

    def _mission_event(self, event: Event) -> None:
        if isinstance(event, MissionConfirmed):
            self._runs[event.mission] = _Run(event.t)
        elif isinstance(event, MissionStarted):
            run = self._runs.get(event.mission)
            if run is not None and run.started is None:
                run.started = event.t
            self._current[event.agv] = event.mission
        elif isinstance(event, MissionStateChanged):
            if event.reason == "gave_up":  # back in the queue: no longer in progress until it starts again
                self._current.pop(event.agv, None)
        elif isinstance(event, MissionRevoked):
            self._runs.pop(event.mission, None)
            self._waits.pop(event.mission, None)
        else:
            assert isinstance(event, MissionConcluded)
            self._concluded_now(event)

    def _concluded_now(self, event: MissionConcluded) -> None:
        t = event.t
        if t >= self.env.warmup:
            self._concluded += 1
        self._current.pop(event.agv, None)
        wait = self._waits.pop(event.mission, None)
        if wait is not None:
            self._settled_waits.add(wait)
            self._settled += 1
        run = self._runs.pop(event.mission, None)
        if run is None:  # confirmed before the collector was attached: counted, its times unknown
            return
        started, on_board = run.started, run.on_board
        assert started is not None and on_board is not None  # a concluded mission started and picked up its pallet
        self.observe("mission_time", t - run.confirmed)
        self.observe("empty_leg_time", on_board - started)
        self.observe("loaded_leg_time", t - on_board)
        self.observe("mission_distance", math.fsum(run.distances))

    def _request_closed(self, event: RequestClosed) -> None:
        opened = self._opened.pop(event.request, None)
        mission = event.mission
        if opened is None or mission is None or mission not in self._runs:  # cancelled, or another fleet's mission
            return
        if event.t >= self.env.warmup:
            self._waits[mission] = event.t - opened

    def _length(self, source: str, target: str) -> float:
        nodes = self._nodes
        if nodes is None:
            nodes = self._nodes = {node.id: node for node in self._fleet.graph.nodes}
        return self._fleet.graph.length(nodes[source], nodes[target])

    def _level(self, agv: str, level: float, t: float) -> None:
        levels = self._levels
        if levels is None:  # a prelude event: activation reads the levels
            return
        change = level - levels[agv]
        levels[agv] = level
        self._reported[agv] = t
        if t >= self.env.warmup and change:
            (self._charged if change > 0 else self._consumed).add(abs(change))

    def _state_changed(self, event: AgvStateChanged) -> None:
        states, busy = self._states, self._busy
        if states is None or busy is None:  # a prelude event: activation reads the states
            return
        t = event.t
        before, after = states[event.previous], states[event.state]
        before.update(t, before.value - 1)
        after.update(t, after.value + 1)
        change = (event.state in _UTILIZED) - (event.previous in _UTILIZED)
        if change:
            busy.update(t, busy.value + change)

    def scalar_values(self) -> Mapping[str, float | None]:
        window = self.window
        length = window.length
        size = len(self._agvs)
        states, busy = self._states, self._busy
        values: dict[str, float | None] = {
            "throughput": self._concluded / length if length > 0 else None,
            "missions": float(self._concluded) if length > 0 else None,
            "charges": float(self._charges) if length > 0 else None,
        }
        waits = self._settled_waits.copy()
        for wait in self._waits.values():
            waits.add(wait)
        count = self._settled + len(self._waits)
        values["request_wait"] = waits.value() / count if count else None
        levels = self._levels
        if levels and length > 0:
            consumed, charged = self._consumed.copy(), self._charged.copy()
            for agv in self._fleet.vehicles:  # the levels now: the idle power not yet accounted
                last, now = levels.get(agv.id), agv.battery_level_now()
                if last is None or now is None or now == last:
                    continue
                change = now - last
                if change < 0 and self._reported[agv.id] < window.start:
                    # reported before the window: the idle drain since then counts from the window's start only
                    change = max(change, -agv.agv_type.idle_power * (window.end - window.start))
                (charged if change > 0 else consumed).add(abs(change))
            values["energy_consumed"] = consumed.value()
            values["energy_charged"] = charged.value()
        if states is not None and busy is not None and size:
            for name, signal in states.items():
                mean = signal.mean(window.start, window.end)
                values[f"time_{name.lower()}"] = None if mean is None else mean / size
            mean_busy = busy.mean(window.start, window.end)
            values["utilization"] = None if mean_busy is None else mean_busy / size
        return values


# ---------------------------------------------------------------------------------------------------------
# Traffic KPIs
# ---------------------------------------------------------------------------------------------------------


class TrafficKPIs(Collector):
    """Traffic KPIs of a fleet (traffic spec §11.4), keyed ``"<fleet id>/<name>"``.

    Events of vehicles outside the fleet are ignored. The counts include the events at or after the warm-up:

    - ``blocked_time``: the time the fleet's vehicles spent in waits (``traffic.wait_started`` to
      ``traffic.wait_ended``), clipped to the observation window; a wait still open at the end counts up to the
      window end;
    - ``waits``: ``traffic.wait_started``; ``stuck_waits``: ``traffic.wait_stuck``;
    - ``deadlocks_resolved``: ``traffic.deadlock`` events with a victim; ``deadlocks_unresolved``: those with the
      action ``unresolved``. A detection that resolves several victims counts one per event; a deadlock belongs to
      the fleet when any of its vehicles does;
    - ``reroutes``: ``agv.routed`` with reason ``blocked`` or ``deadlock``; ``make_way_moves``: reason ``make_way``;
    - ``give_ups``: ``mission.state_changed`` with reason ``gave_up``, a mission's unloaded travel given up in traffic
      (the give-up of a rest or make-way move emits no event and is not counted).

    A KPI without observations is left out of :meth:`scalars`, so a fleet under ``FreeFlowController`` has none.
    ``blocked_time`` is reported, possibly 0.0, once any wait of the fleet has started. Deadlocks are counted as
    resolved or unresolved, not by action; the action is in each ``traffic.deadlock`` event. Attach the collector
    before the run.
    """

    kpis: ClassVar = (
        KPI(
            "blocked_time",
            unit="time",
            observation="time_weighted",
            cohort="all",
            aggregation="sum",
            clip="window",
            description="Total time vehicles spent waiting on traffic claims.",
        ),
        _count_kpi("waits", "Waits started."),
        _count_kpi(
            "stuck_waits",
            "Waits reported stuck behind idle or stalled blockers, or behind waiters whose waits are stuck.",
        ),
        _count_kpi("deadlocks_resolved", "Deadlock events with a victim."),
        _count_kpi("deadlocks_unresolved", "Deadlock events where no reaction succeeded."),
        _count_kpi("reroutes", "Routes staged by traffic because of a block or a deadlock."),
        _count_kpi("make_way_moves", "Moves of idle vehicles to make way."),
        _count_kpi("give_ups", "Unloaded travels of missions given up in traffic."),
    )
    subscribes: ClassVar = (
        TrafficWaitStarted,
        TrafficWaitEnded,
        TrafficWaitStuck,
        TrafficDeadlock,
        AgvRouted,
        MissionStateChanged,
    )

    def __init__(self, fleet: Fleet) -> None:
        super().__init__(fleet)
        self._agvs = frozenset(agv.id for agv in fleet.vehicles)
        self._open: dict[str, float] = {}  # vehicle id -> start of its open wait
        self._closed = _ExactSum()  # closed waits, clipped to the window start
        self._seen = False

    def on_event(self, event: Event) -> None:
        if isinstance(event, TrafficDeadlock):
            if self._agvs.isdisjoint(event.agvs):
                return
            if event.victim is not None:
                self.observe("deadlocks_resolved", 1.0)
            if event.action == "unresolved":
                self.observe("deadlocks_unresolved", 1.0)
            return
        assert isinstance(
            event, (TrafficWaitStarted, TrafficWaitEnded, TrafficWaitStuck, AgvRouted, MissionStateChanged)
        )
        if event.agv not in self._agvs:
            return
        if isinstance(event, TrafficWaitStarted):
            self._seen = True
            self._open[event.agv] = event.t
            self.observe("waits", 1.0)
        elif isinstance(event, TrafficWaitEnded):
            started = self._open.pop(event.agv, None)
            if started is not None:
                self._closed.add(max(0.0, event.t - max(started, self.env.warmup)))
        elif isinstance(event, TrafficWaitStuck):
            self.observe("stuck_waits", 1.0)
        elif isinstance(event, MissionStateChanged):
            if event.reason == "gave_up":
                self.observe("give_ups", 1.0)
        elif event.reason in ("blocked", "deadlock"):
            self.observe("reroutes", 1.0)
        elif event.reason == "make_way":
            self.observe("make_way_moves", 1.0)

    def scalar_values(self) -> Mapping[str, float | None]:
        if not self._seen:
            return {}
        window = self.window
        closed = self._closed.copy()
        for started in self._open.values():
            closed.add(max(0.0, window.end - max(started, window.start)))
        return {"blocked_time": closed.value()}
