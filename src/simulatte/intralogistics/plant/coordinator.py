"""The plant's coordinator: the generic coordinator with the demand intake (companion D-02, D-03, D-70, D-72, R-07)
and the plant's round (F-21 to F-25).

It issues the orders, releases them (P-01), applies the fixed rules in the plant's round (production, P-03; admission,
T-03), holds the plant's view and validates each answer against its slot (F-24). It applies the area assignments (A-10
to A-13), keeps the commitment of pallets to orders (C-04, C-05) and the orders' staging history (A-30 to A-33), brings
each order's truck to the yard (T-01), admits it to its dock (T-02, T-03) and lets it leave once loaded (T-07). It
keeps the dedication of C vehicles to trucks (F-03, E-08) and raises the first decision point of every vehicle (E-04).
"""

from __future__ import annotations

import bisect
import math
import weakref
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, ClassVar, Literal, NoReturn, cast

from simulatte.entities import FieldSpec, StateSchema
from simulatte.environment import deferrable
from simulatte.events import Deltas
from simulatte.intralogistics.control import Assign, InvalidDecision, ReplacePallet, Revoke, Trigger
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.dock import Truck
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Position
from simulatte.intralogistics.plant.config import TRUCK_CAPACITY
from simulatte.intralogistics.plant.control import PERMITTED, PLANT_RULE_IDS, AssignArea, PlantTrigger
from simulatte.intralogistics.plant.demand import (
    TRACE_FILE,
    DemandError,
    DemandTrace,
    Order,
    canonical_order,
    check_order,
    issue_problem,
    trace_header,
    trace_line,
)
from simulatte.intralogistics.plant.events import (
    PLANT_COORDINATOR,
    AreaFreed,
    ColumnDone,
    ColumnOpened,
    CommitmentMade,
    CommitmentReleased,
    DedicationEnded,
    DedicationStarted,
    OrderAssigned,
    OrderCompleted,
    OrderIssued,
    OrderLoaded,
    OrderReleased,
    OrderStaged,
    TruckAdmitted,
    TruckYardArrived,
)
from simulatte.intralogistics.plant.holders import OrderTruck, ShippingArea, WarehouseRack
from simulatte.intralogistics.plant.orders import ShippingOrder
from simulatte.intralogistics.plant.production import Batch, Production, ProductionLine, production_times
from simulatte.intralogistics.plant.rules import mission_type
from simulatte.intralogistics.plant.view import PlantView

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator, Mapping, Sequence
    from pathlib import Path

    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.dock import Dock
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.control import PlantController
    from simulatte.intralogistics.plant.demand import DemandContext, DemandFactory, DemandGenerator
    from simulatte.intralogistics.rack import Rack
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.staging import StagingArea

__all__ = ["TRUCK_PREFIX", "PlantCoordinator"]

TRUCK_PREFIX = "truck-order-"
"""The prefix of the names of the trucks the coordinator admits, ``truck-order-<sequence>`` (T-03)."""

_SLOT_TYPES: Mapping[str, frozenset[str]] = MappingProxyType(
    {"missions_ab": frozenset({"A", "B"}), "missions_c": frozenset({"C"})}
)
"""The mission types each missions slot decides (F-24)."""

STAGES: tuple[str, ...] = ("issued", "released", "assigned", "in_yard", "at_dock")
"""The values of an open order's recorded ``state`` (W100), in the order of an order's life: the furthest it reached of
issued, released (P-01), assigned to an area (A-11), its truck in the yard (T-01) and its truck at its dock (T-03)."""

_RANK = MappingProxyType({stage: rank for rank, stage in enumerate(STAGES)})


class PlantCoordinator(Coordinator, kind=PLANT_COORDINATOR):
    """The coordinator of a plant: the generic coordinator of `fleets` and `controller`, and the demand intake.

    **The intake** (D-03). When the environment activates, after the coordinator's own activation, `demand` is called
    once with `context` (what it raises comes out of the activation unchanged), and one process asks the generator for
    its first order, then for the next one each time it issues an order. An order whose issue is at or after `horizon`
    is dropped unchecked and ends the intake (D-70), and so does None. Otherwise the issue is checked at once
    (``issue_problem``), the process waits until the issue, and there checks the whole order (``check_order``, with
    ``Q`` the generator's ``quantity`` when it declares one, D-02). A violation raises
    :class:`~simulatte.intralogistics.plant.demand.DemandError` out of the run, naming the generator, the order, the
    output and the constraint; it is not a ``RunFailure`` (R-07). At the issue the order becomes a
    :class:`~simulatte.intralogistics.plant.orders.ShippingOrder` (:meth:`orders`), ``order.issued`` is emitted and
    ``ORDER_ISSUED`` is raised with the shipping order as subject.

    **The demand trace** (D-70, D-71). Every issued order is recorded, before anything else happens at its issue:
    :attr:`demand_trace` holds the orders issued so far. When ``env.artifacts_dir`` is set, the directory is made at
    activation and the trace's file :data:`~simulatte.intralogistics.plant.demand.TRACE_FILE` written there with its
    header; each issued order's line is then appended at its issue, the file opened, written and closed each time, so
    that a run stopped by an error leaves the orders it issued. When `demand` is a
    :class:`~simulatte.intralogistics.plant.demand.DemandTrace`, no factory or generator is called: the intake takes
    the trace's orders in turn, with the same checks (D-02) and the same end at the horizon, ``Q`` unchecked, and the
    generator named in a demand error is ``demand-trace <sha256>``.

    **Release and production** (P-01 to P-05). At the issue the order's release is ``appointment - k``; at that instant
    (at once when it is not later than the issue) ``order.released`` is emitted and ``ORDER_RELEASED`` raised with the
    shipping order as subject. The plant's round (:meth:`before_round`) runs the fixed rules before the slots are asked:
    production assignment (:class:`~simulatte.intralogistics.plant.production.Production`; admission follows it). A
    production line's events raise ``PALLET_READY`` (subject the pallet) and ``LINE_FREED`` (subject the line); the
    round runs only at an instant at which a trigger was raised, so each change that can enable an assignment raises
    one at its own instant.

    **Storage** (K-05, C-01). Each rack of `racks` must be a
    :class:`~simulatte.intralogistics.plant.holders.WarehouseRack` (``TypeError`` otherwise), whose drop-off end comes
    here (:meth:`stored`): the pallet's warehouse entry time is set (:meth:`entered_at`) and ``PALLET_STORED`` raised
    with the pallet as subject.

    **Aisles** (W72, companion G-38). `aisles` maps the id of each aisle zone, ``aisle:W<k>``, to the ids of its member
    nodes (``PlantNetwork.aisle_zones``); :meth:`aisle_at` gives the aisle of a node. The plant's mission rules raise
    ``AISLE_LEFT`` with the zone's id as subject when a vehicle departs from a node of an aisle to a node outside it.
    The plant enforces nothing about aisles beyond the zone of its traffic controller: keeping one active mission per
    aisle is a rule of a policy (the view's :meth:`~simulatte.intralogistics.plant.view.PlantView.held_aisles`).

    **Areas and commitment** (A-10 to A-13, A-30 to A-32, C-04, C-05). `areas` maps each staging area, by (dock, area),
    to its dock; each must be a :class:`~simulatte.intralogistics.plant.holders.ShippingArea` (``TypeError`` otherwise),
    whose drop-off and pick-up ends come here (:meth:`staged`, :meth:`unstaged`). An
    :class:`~simulatte.intralogistics.plant.control.AssignArea` is applied here (:meth:`apply`): the order gets the
    area, its dock and the next assignment sequence number, joins its dock's queue (T-02, :meth:`dock_queue`),
    ``order.assigned`` is emitted, ``COLUMN_OPENED`` and ``AREA_ASSIGNED`` are raised with the order as subject, and
    admission is checked at once (:meth:`admit`). The plant's mission rules commit a pallet to its order at the
    confirmation of its B mission, release it at the mission's revocation and swap it at a replacement
    (:meth:`commitment`). At a C pick-up the order's pick column completes (``column.done``, ``COLUMN_DONE``, A-33) and,
    after its last pick-up, the area is freed (``area.freed``, ``AREA_FREED`` with the area as subject, A-13).
    :meth:`row_at` gives the row of a node, the id of its lane zone (G-34); keeping one active mission per row is a
    rule of a policy (F-34, the view's :meth:`~simulatte.intralogistics.plant.view.PlantView.held_rows`).

    **The yard, admission and departure** (T-01 to T-03, T-07). At an issue whose truck's actual arrival is before the
    horizon, the arrival is scheduled (the demand's :class:`~simulatte.intralogistics.plant.demand.Order` is kept here
    until then, never shown to the slots): at that instant the order's ``actual_arrival`` is set, its truck joins the
    yard (a queue outside the network, :meth:`yard`), ``truck.yard_arrived`` is emitted and ``TRUCK_IN_YARD`` raised
    with the order as subject. Admission (:meth:`admit`) runs in the plant's round after production and at once after
    an area assignment: for each dock that holds no truck, only the first order of its queue whose truck has not
    entered is considered, and its truck enters when it is in the yard, as the
    :class:`~simulatte.intralogistics.dock.Truck` ``truck-order-<sequence>`` (``truck.arrived``), then
    ``truck.admitted`` and ``TRUCK_ADMITTED`` with the order as subject. When a C mission concludes, the vehicle out of
    the truck, and the truck holds the order's ``q`` pallets (:meth:`loaded`), the truck departs, the order is completed
    (``order.completed``, ``loading_end`` now), leaves its dock's queue, and ``DOCK_FREED`` (subject the dock) and
    ``ORDER_COMPLETED`` (subject the order) are raised; the round that follows admits the next truck.

    **Dedication** (F-03, E-08). Under dedicated management of fleet C (``fleets.management_C``), the confirmation of a
    vehicle's first C mission for a truck dedicates the vehicle to it (``dedication.started``, :meth:`dedication`,
    :meth:`dedicated_to`); the plant's mission rules refuse a C mission of a vehicle dedicated to another truck and one
    for a truck with another dedicated vehicle. The dedication ends when the truck leaves (``departed``) or the vehicle
    is sent to charge (``charging``): ``dedication.ended`` and ``DEDICATION_ENDED`` with the truck as subject. Under
    shared management no vehicle is dedicated.

    **The first decision point** (E-04). At activation, after the intake has started, ``VEHICLE_IDLE`` is raised for
    every vehicle of the plant, whatever the battery mode: the generic layer raises no vehicle trigger at activation,
    and the charging slot is asked for every vehicle at the start.

    **The plant's round** (F-21 to F-25). The slots receive a
    :class:`~simulatte.intralogistics.plant.view.PlantView` (:attr:`view`). In the round, :meth:`apply` refuses an
    answer outside its slot's decisions (``not_permitted``, F-24) before it applies it; :meth:`inputs` adds to the
    diagnosis of an invalid decision the companion id of the rule (``rule_id``), the mission's type, the order of an
    area assignment and the answers of the helper slots asked in the round. `roles` maps ``"A"``, ``"B"`` and ``"C"``
    to the fleet that serves each (:meth:`fleet_of`); `config` is the configuration with its defaults.

    **The recorded state** (W100). The entity kind is ``plant_coordinator``: the generic coordinator's ``requests``,
    and what has happened to the orders and the trucks, never a realisation before its event (W76):

    - ``yard``: the trucks in the yard, as :meth:`yard` orders them (by arrival, then order sequence), each the map
      ``{"order": <order id>, "arrival": <the instant it arrived>}``; inserted at ``truck.yard_arrived`` (T-01) and
      removed at ``truck.admitted`` (T-03).
    - ``orders``: the open orders, issued and not completed, by order id, each the map of ``appointment``,
      ``deadline`` and ``release`` (floats), ``state`` (one of :data:`STAGES`), ``quantity`` (the pallets required),
      ``staged`` (the drop-offs made for it in its area, ``order.staged``), ``loaded`` (the pallets dropped off in its
      truck, ``order.loaded``), ``area`` and ``dock`` (ids, null before its assignment), ``area_freed`` (A-13),
      ``truck_arrival`` (null until its truck arrives in the yard) and ``truck`` (the truck entity's id from its
      admission, else null). Each change puts the whole record; the record is deleted at ``order.completed`` (T-07).
    - ``completed`` and ``completed_late``: the orders completed since the start of the run, warm-up included, and,
      of those, the ones whose ``loading_end`` is after their deadline. Neither is a KPI: ``orders_completed`` counts
      the completed orders of ``O_W``, those whose deadline is in the observation window (M-02), and
      ``orders_completed_in_window`` the orders whose ``loading_end`` is in the window, whatever their deadline (M-15).
      An open order past its deadline is late by what has happened; a reader
      compares the deadline with the time, and no event marks the deadline.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "requests": FieldSpec("str", collection="list"),
            "yard": FieldSpec("map", collection="list"),
            "orders": FieldSpec("map", collection="map"),
            "completed": FieldSpec("int"),
            "completed_late": FieldSpec("int"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        fleets: Sequence[Fleet],
        controller: PlantController,
        demand: DemandFactory | DemandTrace,
        context: DemandContext,
        skus: Sequence[SKU],
        lines: Sequence[ProductionLine],
        racks: Sequence[Rack] = (),
        areas: Mapping[StagingArea, Dock] = MappingProxyType({}),
        aisles: Mapping[str, Sequence[str]] = MappingProxyType({}),
        roles: Mapping[str, Fleet],
        config: PlantConfig,
        horizon: float,
        max_round_decisions: int = 10_000,
        name: str | None = None,
        label: str | None = None,
    ) -> None:
        self._demand = demand
        self._context = context
        self._skus = MappingProxyType({sku.id: sku for sku in skus})
        self.horizon = horizon
        """The end of the run, ``t_1`` (R-03): no order is issued at or after it."""
        self._orders: list[ShippingOrder] = []
        self._issued: list[Order] = []  # every issued order, canonical, by sequence (D-70)
        self._trace_file: Path | None = None  # the trace's file under env.artifacts_dir, when it is set
        self._lines = tuple(sorted(lines, key=lambda line: line.index))
        self._racks = tuple(racks)
        for rack in self._racks:
            if not isinstance(rack, WarehouseRack):
                raise TypeError(
                    f"PlantCoordinator: a rack of the plant forwards its drop-offs (a WarehouseRack); {rack.id} is a "
                    f"{type(rack).__name__}"
                )
        self._areas: Mapping[StagingArea, Dock] = MappingProxyType(dict(areas))
        for area in self._areas:
            if not isinstance(area, ShippingArea):
                raise TypeError(
                    f"PlantCoordinator: a staging area of the plant forwards its drop-offs (a ShippingArea); {area.id} "
                    f"is a {type(area).__name__}"
                )
        self._holding: dict[StagingArea, ShippingOrder | None] = dict.fromkeys(self._areas)
        self._docks: tuple[Dock, ...] = tuple(dict.fromkeys(self._areas.values()))
        self._queues: dict[Dock, list[ShippingOrder]] = {}
        # the demand's order of each issued order whose truck is still to arrive, never shown (D-72)
        self._sources: dict[ShippingOrder, Order] = {}
        self._yard: list[ShippingOrder] = []  # the orders whose truck is in the yard, in arrival order (T-01)
        self._trucks: dict[Truck, ShippingOrder] = {}  # each truck at a dock and its order (T-03, T-04)
        self._assignments = 0  # the sequence number of the last area assignment (A-11)
        self._commitments: weakref.WeakKeyDictionary[Pallet, ShippingOrder] = weakref.WeakKeyDictionary()
        self._access: dict[Node, StagingArea] | None = None  # each row's access nodes, resolved on first use
        self._rows: dict[str, str] | None = None  # each node id of a row and its lane zone's id, resolved on first use
        self._aisles: Mapping[str, str] = MappingProxyType(  # each node id of an aisle zone and the zone's id (W72)
            {member: aisle for aisle, members in aisles.items() for member in members}
        )
        self._roles: Mapping[str, Fleet] = MappingProxyType(dict(roles))
        self._config = config
        self._production_times = production_times(config)
        self._entries: weakref.WeakKeyDictionary[Pallet, float] = weakref.WeakKeyDictionary()
        self._helpers: list[dict[str, Any]] = []  # the helper slots asked in the round running, with their answers
        self._error: InvalidDecision | None = None  # the error of the invalid decision being diagnosed
        self._dedications: dict[AGV, Truck] = {}  # each dedicated C vehicle and its truck (F-03)
        self._dedicated: dict[Truck, AGV] = {}  # each truck with a dedicated vehicle and that vehicle
        # The recorded state (W100), changed only where its event is emitted, so that it equals the replay of the deltas
        # at every event: the yard as recorded and each open order's record by id; the counts of completed orders.
        self._shown_yard: list[ShippingOrder] = []
        self._records: dict[str, dict[str, Any]] = {}
        self._completed = 0
        self._late = 0
        super().__init__(
            env=env,
            fleets=fleets,
            controller=controller,
            max_round_decisions=max_round_decisions,
            name=name,
            label=label,
        )
        # The generic coordinator builds its own view and takes no other: the plant's replaces it before anything reads
        # it (every read is ``self._view`` at call time).
        self._view = PlantView(self, self._raised_pairs)
        for rack in self._racks:
            cast("WarehouseRack", rack)._listener = self
        for area in self._areas:
            cast("ShippingArea", area)._listener = self
        self._production = Production(self, self._lines, self._production_times)
        self._start_intake()
        self._start_vehicles()

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the generic coordinator's, the yard, the open orders and the counts (W100)."""
        state = super().snapshot()
        state["yard"] = [{"order": order.id, "arrival": order.actual_arrival} for order in self._shown_yard]
        state["orders"] = {order: dict(record) for order, record in self._records.items()}
        state["completed"] = self._completed
        state["completed_late"] = self._late
        return state

    def _record(self, order: ShippingOrder, stage: str | None = None, **changes: Any) -> dict[str, Any]:
        """W100: the record of `order` with `changes`, its state advanced to `stage` when that is further on; kept as
        the order's record and returned."""
        record = self._records[order.id]
        if stage is not None and _RANK[stage] > _RANK[record["state"]]:
            changes["state"] = stage
        record = self._records[order.id] = {**record, **changes}
        return record

    def _put(self, order: ShippingOrder, record: dict[str, Any]) -> Deltas:
        """The deltas that put `record` as the record of `order` in ``orders``."""
        return Deltas.build().put(self.id, "orders", order.id, record).done()

    @property
    def demand_trace(self) -> DemandTrace:
        """The demand trace of the orders issued so far (D-70)."""
        return DemandTrace(self._context.skus, tuple(self._issued))

    @property
    def skus(self) -> Mapping[str, SKU]:
        """The plant's SKUs by id, in master order."""
        return self._skus

    @property
    def lines(self) -> tuple[ProductionLine, ...]:
        """The production lines, by index."""
        return self._lines

    @property
    def racks(self) -> tuple[Rack, ...]:
        """The racks of the warehouse, by service aisle."""
        return self._racks

    @property
    def areas(self) -> tuple[StagingArea, ...]:
        """The staging areas, by (dock, area)."""
        return tuple(self._areas)

    @property
    def docks(self) -> tuple[Dock, ...]:
        """The docks of the staging areas, by index."""
        return self._docks

    def dock_of(self, area: StagingArea) -> Dock:
        """The dock `area` belongs to (A-01)."""
        return self._areas[area]

    def order_of(self, area: StagingArea) -> ShippingOrder | None:
        """The order `area` holds, or None for a free area (A-01, A-13)."""
        return self._holding.get(area)

    def dock_queue(self, dock: Dock) -> tuple[ShippingOrder, ...]:
        """The orders assigned to the areas of `dock`, in assignment order (T-02): each once, whatever area it was
        given, until its truck leaves (T-07)."""
        return tuple(self._queues.get(dock, ()))

    def yard(self) -> tuple[ShippingOrder, ...]:
        """The orders whose truck is in the yard (arrived, not entered), by arrival, then sequence (T-01)."""
        return tuple(sorted(self._yard, key=lambda order: (order.actual_arrival, order.sequence)))

    def commitment(self, pallet: Pallet) -> ShippingOrder | None:
        """The order `pallet` is committed to (C-04), or None; a commitment holds through delivery."""
        return self._commitments.get(pallet)

    def _committed_to(self, order: ShippingOrder) -> tuple[Pallet, ...]:
        """The pallets committed to `order` that are still in the model (C-04), by creation order; a pallet that left
        with its truck is not among them (T-07)."""
        found = [
            pallet for pallet, held in list(self._commitments.items()) if held is order and pallet.holder is not None
        ]
        return tuple(sorted(found, key=lambda pallet: int(pallet.id.rpartition("-")[2])))

    @property
    def dedicated_c(self) -> bool:
        """Whether fleet C is under dedicated management (F-03)."""
        return self._config.fleets.management_C == "dedicated"

    def dedication(self, agv: AGV) -> Truck | None:
        """The truck the C vehicle `agv` is dedicated to (F-03), or None."""
        return self._dedications.get(agv)

    def dedicated_to(self, truck: Truck) -> AGV | None:
        """The C vehicle dedicated to `truck` (F-03), or None."""
        return self._dedicated.get(truck)

    def _dedicate(self, agv: AGV, truck: Truck) -> None:
        """F-03: `agv` serves only `truck` from now, and no other C vehicle serves it (``dedication.started``)."""
        self._dedications[agv] = truck
        self._dedicated[truck] = agv
        env = self.env
        if env.wants(DedicationStarted):
            env.emit(DedicationStarted(agv=agv.id, truck=truck.id, deltas=Deltas.EMPTY))

    def _end_dedication(self, agv: AGV, reason: Literal["departed", "charging"]) -> None:
        """F-03, E-08: the dedication of `agv` ends for `reason` (``dedication.ended``, ``DEDICATION_ENDED`` with the
        truck as subject); nothing for a vehicle that is not dedicated."""
        truck = self._dedications.pop(agv, None)
        if truck is None:
            return
        del self._dedicated[truck]
        env = self.env
        if env.wants(DedicationEnded):
            env.emit(DedicationEnded(agv=agv.id, truck=truck.id, reason=reason, deltas=Deltas.EMPTY))
        self.raise_trigger(PlantTrigger.DEDICATION_ENDED, truck)

    @property
    def config(self) -> PlantConfig:
        """The plant's configuration with its defaults."""
        return self._config

    @property
    def k(self) -> float:
        """The production lead ``k`` in seconds (P-01)."""
        return self._context.k

    @property
    def view(self) -> PlantView:
        """The plant's read-only view, which the slots receive."""
        return cast("PlantView", self._view)

    def fleet_of(self, role: Literal["A", "B", "C"]) -> Fleet:
        """The fleet that serves `role` (F-02): the AB fleet for A and B under shared management; ``ValueError`` for
        another role."""
        fleet = self._roles.get(role)
        if fleet is None:
            raise ValueError(f"fleet_of: the role is 'A', 'B' or 'C' of a plant's fleets, got {role!r}")
        return fleet

    def entered_at(self, pallet: Pallet) -> float | None:
        """The warehouse entry time of `pallet`, the end of its last base drop-off into a rack slot (C-01, K-05); None
        before it."""
        return self._entries.get(pallet)

    def stored(self, position: Position, pallet: Pallet) -> None:
        """The end of the base drop-off of `pallet` into the rack slot `position` (K-05): its warehouse entry time is
        now (C-01) and ``PALLET_STORED`` is raised with the pallet as subject."""
        self._entries[pallet] = float(self.env.now)
        self.raise_trigger(PlantTrigger.PALLET_STORED, pallet)

    def staged(self, position: Position, pallet: Pallet) -> None:
        """The end of the drop-off of `pallet` at the staging position `position` (A-30, A-31). For a pallet committed
        to the order its area holds, the drop-off is marked in the order's history; ``PALLET_STAGED`` is raised with the
        pallet as subject; and when the drop-off completed the order's open column, the next column of its sequence
        opens: ``column.opened`` and ``COLUMN_OPENED`` with the order as subject."""
        self.raise_trigger(PlantTrigger.PALLET_STAGED, pallet)
        order = self._commitments.get(pallet)
        if order is None or self._holding.get(cast("StagingArea", position.holder)) is not order:
            return  # a pallet of no order this area holds (a mission under other rules): no history
        before = order.open_column
        order._drop(position, pallet)
        record = self._record(order, staged=self._records[order.id]["staged"] + 1)
        env = self.env
        area = cast("StagingArea", position.holder)
        if env.wants(OrderStaged):
            env.emit(
                OrderStaged(
                    order=order.id,
                    area=area.id,
                    position=position.id,
                    pallet=pallet.id,
                    deltas=self._put(order, record),
                )
            )
        column = order.open_column
        if column is not None and column != before:
            if env.wants(ColumnOpened):
                env.emit(ColumnOpened(order=order.id, area=area.id, column=column, deltas=Deltas.EMPTY))
            self.raise_trigger(PlantTrigger.COLUMN_OPENED, order)

    def unstaged(self, position: Position, pallet: Pallet) -> None:
        """The end of the pick-up of `pallet` at the staging position `position` (A-33, A-13). For a pallet committed
        to the order its area holds, the pick-up is marked in the order's history; when it was the last expected
        pick-up of the order's pick column, ``column.done`` is emitted and ``COLUMN_DONE`` raised with the order as
        subject; when it was the order's last, the area is freed: ``area.freed`` and ``AREA_FREED`` with the area as
        subject. The order keeps its area, sequence number and dock (A-13)."""
        area = cast("StagingArea", position.holder)
        order = self._commitments.get(pallet)
        if order is None or self._holding.get(area) is not order:
            return  # a pallet of no order this area holds (a mission under other rules): no history
        before = order.pick_column
        order._pick(position, pallet)
        column = order.pick_column
        env = self.env
        if before is not None and column != before:
            if env.wants(ColumnDone):
                env.emit(ColumnDone(order=order.id, area=area.id, column=before, deltas=Deltas.EMPTY))
            self.raise_trigger(PlantTrigger.COLUMN_DONE, order)
        if column is None:
            self._holding[area] = None
            record = self._record(order, area_freed=True)
            if env.wants(AreaFreed):
                env.emit(AreaFreed(area=area.id, order=order.id, deltas=self._put(order, record)))
            self.raise_trigger(PlantTrigger.AREA_FREED, area)

    def access_area(self, node: Node) -> StagingArea | None:
        """The staging area of which `node` is an access node of a row (G-34), or None."""
        access = self._access
        if access is None:
            access = self._access = {
                lane.nodes[end]: area for area in self._areas for lane in area.lanes() for end in (0, -1)
            }
        return access.get(node)

    def row_at(self, node: Node | str) -> str | None:
        """The id of the lane zone of the staging row (``lane:SA<g>.<a>:<r>``, G-34) of which `node`, or the node of
        that id, is a node (an access node or a position's node), or None."""
        rows = self._rows
        if rows is None:
            rows = self._rows = {
                member.id: lane.zone.id for area in self._areas for lane in area.lanes() for member in lane.nodes
            }
        return rows.get(node if isinstance(node, str) else node.id)

    def aisle_at(self, node: Node | str) -> str | None:
        """The id of the aisle zone (W72, G-38) of which `node`, or the node of that id, is a member, or None."""
        return self._aisles.get(node if isinstance(node, str) else node.id)

    def orders(self) -> tuple[ShippingOrder, ...]:
        """The orders issued so far, by sequence."""
        return tuple(self._orders)

    def batches(self) -> tuple[Batch, ...]:
        """The batches of the released orders, in release order and then by composition (P-02)."""
        return self._production.batches()

    def before_round(self) -> None:
        """The plant's round, before the slots are asked (F-21, W50): production assignment (P-03, P-04), then
        admission (T-03)."""
        super().before_round()
        self._helpers.clear()
        self._production.assign()
        self.admit()

    def admit(self) -> None:
        """Admission (T-03), checked in the plant's round after production assignment and at once after an area
        assignment (F-21): for each dock in index order that holds no truck, the first order of its queue whose truck
        has not entered; its truck enters when it is in the yard, and otherwise no later truck enters. Admission does
        not look at appointments, arrival order or the progress of preparation (T-03)."""
        for dock in self._docks:
            if dock.truck is not None:
                continue
            for order in self._queues.get(dock, ()):
                if order.entered_at is None:
                    if order.actual_arrival is not None:
                        self._enter(order, dock)
                    break

    def _enter(self, order: ShippingOrder, dock: Dock) -> None:
        """T-03: the truck of `order` leaves the yard and enters `dock` (``truck.arrived``, ``truck.admitted``,
        ``TRUCK_ADMITTED``)."""
        env = self.env
        self._yard.remove(order)  # first, so that the truck is never both in the yard and an entity
        truck = OrderTruck(
            listener=self, env=env, dock=dock, capacity=TRUCK_CAPACITY, name=f"{TRUCK_PREFIX}{order.sequence}"
        )
        self._trucks[truck] = order
        order._truck, order._entered_at = truck, float(env.now)
        arrival = {"order": order.id, "arrival": order.actual_arrival}
        self._shown_yard.remove(order)
        record = self._record(order, "at_dock", truck=truck.id)
        if env.wants(TruckAdmitted):
            deltas = Deltas.build().remove(self.id, "yard", arrival).put(self.id, "orders", order.id, record).done()
            env.emit(TruckAdmitted(order=order.id, dock=dock.id, truck=truck.id, deltas=deltas))
        self.raise_trigger(PlantTrigger.TRUCK_ADMITTED, order)

    def truck_loaded(self, truck: Truck, position: Position, pallet: Pallet) -> None:
        """The end of the drop-off of `pallet` at `position` of `truck` (T-06): the order of the truck counts one more
        pallet loaded (``order.loaded``, W100). Only the trucks the plant admits call it, and a truck takes no drop-off
        once it has left (``Truck.depart``), so its order is open."""
        order = self._trucks[truck]
        record = self._record(order, loaded=self._records[order.id]["loaded"] + 1)
        env = self.env
        if env.wants(OrderLoaded):
            env.emit(
                OrderLoaded(
                    order=order.id,
                    truck=truck.id,
                    position=position.id,
                    pallet=pallet.id,
                    deltas=self._put(order, record),
                )
            )

    def loaded(self, truck: Truck) -> None:
        """A C mission into `truck` concluded, its vehicle out of the truck (T-06): when the truck holds the ``q``
        pallets of its order, it departs (T-07): ``truck.depart()``, then ``order.completed`` with ``loading_end`` now;
        the order leaves its dock's queue, the dock is free (``DOCK_FREED``, subject the dock) and ``ORDER_COMPLETED``
        is raised with the order as subject; a vehicle dedicated to the truck loses its dedication (``departed``, F-03).
        Nothing for a truck the plant did not admit."""
        order = self._trucks.get(truck)
        if order is None or sum(position.pallet is not None for position in truck.positions) < order.quantity:
            return
        truck.depart()
        env = self.env
        del self._trucks[truck]
        dock = truck.dock
        self._queues[dock].remove(order)
        order._truck, order._loading_end = None, float(env.now)
        del self._records[order.id]
        self._completed += 1
        self._late += order._loading_end > order.deadline
        if env.wants(OrderCompleted):
            deltas = (
                Deltas.build()
                .delete(self.id, "orders", order.id)
                .set(self.id, "completed", self._completed)
                .set(self.id, "completed_late", self._late)
                .done()
            )
            env.emit(OrderCompleted(order=order.id, loading_end=order._loading_end, truck=truck.id, deltas=deltas))
        self.raise_trigger(PlantTrigger.DOCK_FREED, dock)
        self.raise_trigger(PlantTrigger.ORDER_COMPLETED, order)
        agv = self._dedicated.get(truck)
        if agv is not None:  # F-03: the truck left
            self._end_dedication(agv, "departed")

    # The plant's decisions (F-24, F-25)

    def apply(self, item: object) -> tuple[str, ...]:
        """Validate and apply `item`. In the round it is a decision of the slot ``controller.asking``, refused
        ``not_permitted`` (F-24) when the slot may not answer its class
        (:data:`~simulatte.intralogistics.plant.control.PERMITTED`; a slot name it does not list, of a joint controller
        that sets its own, is not checked), or when ``missions_ab`` decides a C mission or ``missions_c`` an A or B
        mission (the type of an ``Assign`` from its pallet's holder, of a ``Revoke`` or ``ReplacePallet`` from its
        mission's origin, C-03). A decision whose type is none, or whose vehicle (the mission's, for a ``Revoke`` or
        ``ReplacePallet``) is not of the plant's fleets, is left to the commands' rules (``unknown_vehicle``,
        ``unknown_mission``). Outside the round no slot is asked, so neither check is made: the call is a command of
        any code (W25), validated by its own rules. An :class:`~simulatte.intralogistics.plant.control.AssignArea` is
        the plant's and names the order and the area; every other decision is the generic coordinator's, through the
        fleets' commands and the plant's mission rules."""
        if self._in_round:
            self._check_permitted(item)
        if isinstance(item, AssignArea):
            self._assign_area(item.order, item.area)
            return (item.order.id, item.area.id)
        return super().apply(item)

    def _check_permitted(self, item: object) -> None:
        """F-24: refuse ``not_permitted`` a decision of the slot asked that its class, or its mission's type, puts
        outside the slot's decisions."""
        asking = self.controller.asking
        permitted = PERMITTED.get(asking)
        if permitted is not None and not isinstance(item, permitted):
            raise InvalidDecision("not_permitted", f"the slot {asking} may not answer {type(item).__name__}")
        allowed = _SLOT_TYPES.get(asking)
        if allowed is None:
            return
        origin: Pallet | Position | None = None
        if isinstance(item, Assign) and isinstance(item.pallet, Pallet) and self._ours(item.agv):
            origin = item.pallet
        elif isinstance(item, (Revoke, ReplacePallet)) and isinstance(item.mission, Mission):
            if self._ours(item.mission.agv):
                origin = item.mission.origin
        kind = None if origin is None else mission_type(origin)
        if kind is not None and kind not in allowed:
            raise InvalidDecision("not_permitted", f"the slot {asking} may not decide a {kind} mission")

    def _ours(self, agv: object) -> bool:
        """Whether `agv` is a vehicle of one of the plant's fleets."""
        fleet = getattr(agv, "fleet", None)
        return any(fleet is own for own in self.fleets)

    def _assign_area(self, order: ShippingOrder, area: StagingArea) -> None:
        """A-10 to A-13: validate the assignment of `order` to `area` completely, then apply it.

        Refusals, in this order: ``unknown_order`` and ``unknown_area``, an order or an area that is not the plant's;
        ``order_completed``, a completed order (A-11, T-07); ``order_assigned_once``, an order assigned before, to any
        area (A-11); ``area_not_free``, an area that holds an order (A-01, A-13). Applying: the order gets the area, its
        dock, the next sequence number and the instant (its history of drop-offs, the area's position memory, starts
        empty, A-32), the dock's queue gains it (T-02), ``order.assigned`` is emitted, ``COLUMN_OPENED`` (its column 11)
        and ``AREA_ASSIGNED`` are raised with the order as subject, and admission is checked (:meth:`admit`). Nothing
        else is reserved and no vehicle is needed (A-10, A-12)."""
        if not any(order is known for known in self._orders):
            raise InvalidDecision("unknown_order", f"{_shown(order)} is not an order of {self.id}")
        if not any(area is known for known in self._areas):
            raise InvalidDecision("unknown_area", f"{_shown(area)} is not a staging area of {self.id}")
        if order.completed:
            raise InvalidDecision("order_completed", f"{order.id} was completed at {order.loading_end}")
        if order.assignment is not None:
            assert order.area is not None
            raise InvalidDecision(
                "order_assigned_once", f"{order.id} was assigned to {order.area.id} (assignment {order.assignment})"
            )
        holder = self._holding[area]
        if holder is not None:
            raise InvalidDecision("area_not_free", f"{area.id} holds {holder.id}")
        self._assignments += 1
        dock = self._areas[area]
        order._assign(area, dock, self._assignments, float(self.env.now))
        self._holding[area] = order
        self._queues.setdefault(dock, []).append(order)
        record = self._record(order, "assigned", area=area.id, dock=dock.id)
        env = self.env
        if env.wants(OrderAssigned):
            env.emit(
                OrderAssigned(
                    order=order.id,
                    area=area.id,
                    dock=dock.id,
                    sequence=self._assignments,
                    deltas=self._put(order, record),
                )
            )
        self.raise_trigger(PlantTrigger.COLUMN_OPENED, order)
        self.raise_trigger(PlantTrigger.AREA_ASSIGNED, order)
        self.admit()

    def _commit(self, pallet: Pallet, order: ShippingOrder, mission: Mission) -> None:
        """C-04: `pallet` is committed to `order` by its B mission `mission` (``commitment.made``)."""
        self._commitments[pallet] = order
        order._commit(pallet.sku, 1)
        env = self.env
        if env.wants(CommitmentMade):
            env.emit(CommitmentMade(order=order.id, pallet=pallet.id, mission=mission.id, deltas=Deltas.EMPTY))

    def _release_commitment(self, pallet: Pallet, mission: Mission, reason: str) -> ShippingOrder | None:
        """C-05: the commitment of `pallet` is released, for `reason` (``commitment.released``); returns its order, or
        None for a pallet that was committed to none."""
        order = self._commitments.pop(pallet, None)
        if order is None:
            return None
        order._commit(pallet.sku, -1)
        env = self.env
        if env.wants(CommitmentReleased):
            env.emit(
                CommitmentReleased(
                    order=order.id, pallet=pallet.id, mission=mission.id, reason=reason, deltas=Deltas.EMPTY
                )
            )
        return order

    def inputs(self, item: object) -> dict[str, Any]:
        """The generic inputs of `item`, and the plant's (F-25): ``rule_id``, the companion id of the rule of the
        invalid decision being diagnosed (:data:`~simulatte.intralogistics.plant.control.PLANT_RULE_IDS`); ``type``,
        the type of a mission decided (A, B or C, from its pallet's holder, C-03); ``order``, the id of the order the
        decision bears on: the order an area assignment names and the order held by the destination's area of a B
        mission (None for none), and, only when there is one, the order the pallet of a C mission is committed to and
        for a revocation or a replacement the order its mission's pallet is committed to (C-04), so that a decision
        about an A mission carries no ``order``; ``area`` of an area assignment; ``helpers``, each helper
        slot asked in the round with the subject it was asked about and its answers; and ``dedication``, the id of the
        truck the decision's vehicle of the plant is dedicated to (F-03), None for none.

        For an order the decision bears on, also what the view shows of it: ``residual``, its residual per SKU of its
        composition, by SKU id in composition order (C-04); ``open_column`` and ``pick_column`` (A-31, A-33);
        ``drop_position``, the id of the position its next B mission may drop off at (A-31), or None; ``truck``, the
        id of its truck at its dock (T-03), or None; ``dock``, the id of its dock (A-12), or None before its
        assignment; and, unless the decision is an area assignment, ``area``, the id of its area, or None."""
        found = super().inputs(item)
        error = self._error
        if error is not None:
            found["rule_id"] = PLANT_RULE_IDS.get(error.rule)
        origin: Pallet | Position | None = None
        mission = getattr(item, "mission", None)
        if isinstance(item, (Revoke, ReplacePallet)) and isinstance(mission, Mission):
            origin = mission.origin  # where its pallet was when it was confirmed, also once it is picked up
        elif isinstance(item, Assign):
            origin = item.pallet
        kind = None if origin is None else mission_type(origin)
        if kind is not None:
            found["type"] = kind
        order: ShippingOrder | None = None
        if isinstance(item, AssignArea):
            order = item.order if isinstance(item.order, ShippingOrder) else None
        elif isinstance(item, Assign) and kind == "B" and isinstance(item.destination, Position):
            order = self._holding.get(cast("StagingArea", item.destination.holder))
            found["order"] = None if order is None else order.id
        elif isinstance(item, Assign) and kind == "C" and isinstance(item.pallet, Pallet):
            order = self._commitments.get(item.pallet)
        elif kind is not None and isinstance(mission, Mission):
            order = self._commitments.get(mission.pallet)
        if order is not None:
            found["order"] = order.id
            found |= self._order_inputs(order)
        if isinstance(item, AssignArea):  # by id, also for an ill-typed answer the round refuses
            found["order"] = getattr(item.order, "id", None)
            found["area"] = getattr(item.area, "id", None)
        agv = getattr(item, "agv", None)
        if agv is None and isinstance(mission, Mission):
            agv = mission.agv
        if self._ours(agv):
            truck = self._dedications.get(cast("AGV", agv))
            found["dedication"] = None if truck is None else truck.id
        if self._helpers:
            found["helpers"] = [dict(asked) for asked in self._helpers]
        return found

    def _order_inputs(self, order: ShippingOrder) -> dict[str, Any]:
        """What the view shows of `order` for the diagnosis of an invalid decision (F-25): see :meth:`inputs`."""
        drop = self.view.drop_position(order)
        truck, dock, area = order.truck, order.dock, order.area
        return {
            "residual": {sku.id: order.residual(sku) for sku, _ in order.composition},
            "open_column": order.open_column,
            "pick_column": order.pick_column,
            "drop_position": None if drop is None else drop.id,
            "truck": None if truck is None else truck.id,
            "dock": None if dock is None else dock.id,
            "area": None if area is None else area.id,
        }

    def _helper_asked(self, slot: str, subject: str, answers: Sequence[object]) -> None:
        """A helper slot was asked through the view: kept for the diagnosis of the round."""
        shown = [getattr(answer, "id", repr(answer)) for answer in answers]
        self._helpers.append({"slot": slot, "subject": subject, "answers": shown})

    def _answer(self, item: object, error: InvalidDecision) -> str:
        """A helper's refused answer as the ids of its items (I9): the last answer recorded for the helper slot the
        error names, when the error was raised while a slot was asked; else the decision's ``repr``."""
        if item is None and error.slot in ("storage", "retrieval") and self._helpers:
            asked = self._helpers[-1]
            if asked["slot"] == error.slot:
                return f"[{', '.join(map(str, asked['answers']))}]"
        return super()._answer(item, error)

    def _invalid(self, item: object, error: InvalidDecision) -> NoReturn:
        """The generic failure of an invalid decision, with the error kept while :meth:`inputs` reads it. The round's
        end check of F-13 names the slot ``rest``; under a joint controller, which decides rest itself (F-20), the
        diagnosis names ``controller`` instead."""
        if (
            error.slot == "rest"
            and error.rule == "stay_on_service_node"
            and cast("PlantController", self.controller).joint
        ):
            error = InvalidDecision(error.rule, error.message, slot="controller")
        self._error = error
        try:
            super()._invalid(item, error)
        finally:
            self._error = None

    # The intake (D-03)

    @deferrable
    def _start_intake(self) -> None:
        """At activation, after the coordinator's own activation: write the trace's header when ``env.artifacts_dir``
        is set (D-70), call the factory, outside any process so that what it raises leaves the activation as it was
        raised, or take the given trace's orders (D-71), and start the intake process."""
        directory = self.env.artifacts_dir
        if directory is not None:
            directory.mkdir(parents=True, exist_ok=True)
            self._trace_file = directory / TRACE_FILE
            self._trace_file.write_bytes(trace_header(self._context.skus))
        demand = self._demand
        generator: DemandGenerator
        if isinstance(demand, DemandTrace):
            generator = _Replay("demand-trace " + demand.sha256, iter(demand.orders))
        else:
            generator = demand(self._context)
        self.env.process(self._intake(generator))

    @deferrable
    def _start_vehicles(self) -> None:
        """E-04: at activation, every vehicle of the plant is idle, a decision point of the charging slot; the generic
        layer raises no vehicle trigger at activation, so ``VEHICLE_IDLE`` is raised here for each, in fleet order."""
        for fleet in self.fleets:
            for agv in fleet.vehicles:
                self.raise_trigger(Trigger.VEHICLE_IDLE, agv)

    def _intake(self, generator: DemandGenerator) -> Generator[simpy.Event, Any, None]:
        context = self._context
        name = str(getattr(generator, "name", type(generator).__name__))
        quantity = getattr(generator, "quantity", None)
        previous: Order | None = None
        while True:
            order = generator.next_order()
            if order is None:
                return
            if not isinstance(order, Order):
                raise DemandError(name, None, repr(order), "the generator yields an Order or None")
            issue = order.issue
            if isinstance(issue, (int, float)) and not isinstance(issue, bool) and issue >= self.horizon:
                return  # D-70: at or after the end of the run, not issued and not checked
            problem = issue_problem(order, previous)
            if problem is not None:
                raise DemandError(name, order.sequence, repr(order), problem)
            yield from self._until(float(issue))
            problem = check_order(order, previous=previous, skus=context.skus, k=context.k, Q=quantity)
            if problem is not None:
                raise DemandError(name, order.sequence, repr(order), problem)
            self._issue(order)
            previous = order

    def _until(self, until: float) -> Generator[simpy.Event, Any, None]:
        """Wait until exactly `until`, not earlier than now: a step that would overshoot it is shortened, and a step
        that falls short of it is completed by an exact difference."""
        env = self.env
        now = float(env.now)
        delay = until - now
        while now + delay > until:
            delay = math.nextafter(delay, -math.inf)
        yield env.timeout(delay)
        if env.now < until:
            yield env.timeout(until - env.now)

    def _issue(self, order: Order) -> None:
        """Issue `order` now (D-72): record it in the demand trace and append its line to the trace's file when there
        is one (D-70), then its shipping order, ``order.issued`` and ``ORDER_ISSUED``."""
        recorded = canonical_order(order)
        self._issued.append(recorded)
        if self._trace_file is not None:
            with self._trace_file.open("ab") as file:
                file.write(trace_line(recorded))
        appointment = float(order.appointment)
        shipping = ShippingOrder(
            id=order.id,
            sequence=order.sequence,
            issue=float(order.issue),
            appointment=appointment,
            deadline=float(order.deadline),
            release=appointment - self._context.k,
            composition=tuple((self._skus[sku], quantity) for sku, quantity in order.composition),
            quantity=order.quantity,
        )
        self._orders.append(shipping)
        record = self._records[shipping.id] = {
            "appointment": shipping.appointment,
            "deadline": shipping.deadline,
            "release": shipping.release,
            "state": "issued",
            "quantity": shipping.quantity,
            "staged": 0,
            "loaded": 0,
            "area": None,
            "dock": None,
            "area_freed": False,
            "truck_arrival": None,
            "truck": None,
        }
        env = self.env
        if env.wants(OrderIssued):
            env.emit(
                OrderIssued(
                    order=shipping.id,
                    sequence=shipping.sequence,
                    issue=shipping.issue,
                    composition=tuple((sku, quantity) for sku, quantity in order.composition),
                    appointment=shipping.appointment,
                    deadline=shipping.deadline,
                    deltas=self._put(shipping, record),
                )
            )
        self.raise_trigger(PlantTrigger.ORDER_ISSUED, shipping)
        if shipping.release <= float(env.now):
            self._release(shipping)
        else:
            env.process(self._release_at(shipping))
        arrival = float(order.actual_arrival)
        if arrival < self.horizon:  # T-01: a truck arriving at or after the end of the run never arrives
            self._sources[shipping] = order
            if arrival <= float(env.now):
                self._arrive(shipping)
            else:
                env.process(self._arrive_at(shipping, arrival))

    def _release_at(self, order: ShippingOrder) -> Generator[simpy.Event, Any, None]:
        yield from self._until(order.release)
        self._release(order)

    def _arrive_at(self, order: ShippingOrder, arrival: float) -> Generator[simpy.Event, Any, None]:
        yield from self._until(arrival)
        self._arrive(order)

    def _arrive(self, order: ShippingOrder) -> None:
        """T-01: the truck of `order` arrives in the yard now, at its actual arrival: the order's ``actual_arrival``
        becomes visible (D-72), ``truck.yard_arrived`` and ``TRUCK_IN_YARD``."""
        env = self.env
        arrival = order._actual_arrival = float(self._sources.pop(order).actual_arrival)
        self._yard.append(order)
        shown = self._shown_yard
        index = bisect.bisect(shown, (arrival, order.sequence), key=_yard_key)
        shown.insert(index, order)
        record = self._record(order, "in_yard", truck_arrival=arrival)
        if env.wants(TruckYardArrived):
            dock = order.dock
            deltas = (
                Deltas.build()
                .insert(self.id, "yard", index, {"order": order.id, "arrival": arrival})
                .put(self.id, "orders", order.id, record)
                .done()
            )
            env.emit(TruckYardArrived(order=order.id, dock=None if dock is None else dock.id, deltas=deltas))
        self.raise_trigger(PlantTrigger.TRUCK_IN_YARD, order)

    def _release(self, order: ShippingOrder) -> None:
        """P-01: `order` is releasable now: ``order.released``, its batches are pending and ``ORDER_RELEASED`` is
        raised."""
        env = self.env
        # an order assigned before its release is further on, and one completed before it has no record: neither changes
        current = self._records.get(order.id)
        record = self._record(order, "released") if current is not None and current["state"] == "issued" else None
        if env.wants(OrderReleased):
            deltas = Deltas.EMPTY if record is None else self._put(order, record)
            env.emit(OrderReleased(order=order.id, release=order.release, deltas=deltas))
        self._production.release(order)
        self.raise_trigger(PlantTrigger.ORDER_RELEASED, order)


def _yard_key(order: ShippingOrder) -> tuple[float, int]:
    """The order of the yard (T-01): by arrival, then sequence."""
    return (cast("float", order.actual_arrival), order.sequence)


def _shown(value: object) -> str:
    ident = getattr(value, "id", None)
    return repr(ident if isinstance(ident, str) else value)


@dataclass
class _Replay:
    """The intake's source of a given trace (D-71): its orders in turn, then None; no generator is called."""

    name: str
    orders: Iterator[Order] = field(repr=False)

    def next_order(self) -> Order | None:
        return next(self.orders, None)
