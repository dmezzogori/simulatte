"""The plant's view: the generic view of the decision round with the queries of the plant (companion F-22; design §6.4).

Like the generic :class:`~simulatte.intralogistics.view.View`, it is read-only: it offers queries and no command, no
random stream of another component and nothing of future demand (D-72). An alternative shown in the view is not a
reservation (F-22): the answers of the storage and retrieval slots, asked through :meth:`PlantView.storage` and
:meth:`PlantView.retrieval`, reserve nothing.
"""

from __future__ import annotations

import ast
import math
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, cast

from simulatte.intralogistics.control import InvalidDecision
from simulatte.intralogistics.lanes import lane_route
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.pallet import Pallet, Position, PositionState
from simulatte.intralogistics.plant.rules import mission_type
from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.routing import RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.view import View

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from enum import StrEnum

    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.dock import Dock, Truck
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.coordinator import PlantCoordinator
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.plant.production import Batch, ProductionLine
    from simulatte.intralogistics.sku import SKU

__all__ = ["COMMITMENT_STATES", "CommitmentState", "PlantView", "forbidden_reads"]

_A_DONE = frozenset({MissionState.CONCLUDED, MissionState.REVOKED})
"""The states in which an A mission no longer holds its aisle (W77)."""

_DONE = _A_DONE
"""The states in which a B or C mission no longer holds its row (F-34): concluded or revoked."""

_B_TO_PICK = frozenset({MissionState.CONFIRMED, MissionState.UNLOADED_TRAVEL, MissionState.PICKING_UP})
"""The states in which a B mission still holds its aisle: until its pallet is picked up (W77)."""

CommitmentState = Literal["in_rack", "to_staging", "in_staging", "to_truck", "delivered"]
"""The state of a committed pallet (C-04): in the rack awaiting its pick-up, on board towards staging, in staging, on
board towards the truck, delivered (in its truck, or gone with it)."""

COMMITMENT_STATES: tuple[CommitmentState, ...] = ("in_rack", "to_staging", "in_staging", "to_truck", "delivered")
"""The five states of C-04, in the order a committed pallet passes through them."""


class PlantView(View):
    """The plant coordinator's read-only view of the live state, passed to every slot of the plant (F-22).

    It holds every query of the generic view and the plant's: the orders, the production lines and the batches, the
    pallets ready on the lines, the racks and their free slots, the aisle of a slot and the aisles held for a vehicle
    (W72), the warehouse entry of a pallet, the staging areas and the orders they hold, the row of a staging position
    and the rows held for a vehicle (F-34, W83), the stock and the commitment of pallets with each order's committed
    pallets by state, the position each order's next drop-off may take, the pallets its C missions may pick and the
    truck position they may fill, the docks with their queues and the yard, the fleets by role and their free
    vehicles, the dedication of C vehicles to trucks, lengths over the plant's network, and the storage and retrieval
    slots' answers.
    Lists are tuples in a fixed order.
    """

    __slots__ = ("_distance_router", "_distances")

    def __init__(
        self, coordinator: PlantCoordinator, raised: Callable[[], tuple[tuple[StrEnum, object | None], ...]]
    ) -> None:
        super().__init__(coordinator, raised)
        self._distance_router = ShortestDistanceRouter()
        self._distances: dict[tuple[Node, Node, tuple[Node, ...], tuple[Node, ...]], float] = {}

    @property
    def _plant(self) -> PlantCoordinator:
        return cast("PlantCoordinator", self._coordinator)

    # The configuration

    @property
    def k(self) -> float:
        """The production lead ``k`` in seconds (P-01): an order is releasable from ``appointment - k``."""
        return self._plant.k

    @property
    def config(self) -> PlantConfig:
        """The plant's configuration with its defaults (``config.with_defaults()``); values are ``Decimal``s, read
        with :func:`~simulatte.intralogistics.plant.exact.exact`.

        The whole configuration is known to policies, the demand's parameters included: the arrival law, its deviation
        (``demand.arrival_deviation``) and the composition parameters. D-72 hides each order's own deviation until its
        truck arrives, not the law it is drawn from, so under a constant deviation a policy can infer an arrival before
        it happens."""
        return self._plant.config

    # Orders and production

    def orders(self) -> tuple[ShippingOrder, ...]:
        """The issued orders that are not completed, by sequence (D-72): an order completes when its truck leaves
        (T-07)."""
        return tuple(order for order in self._plant.orders() if not order.completed)

    def releasable(self) -> tuple[ShippingOrder, ...]:
        """The orders of :meth:`orders` whose release, ``appointment - k``, is not later than now (P-01), by
        (appointment, sequence)."""
        now = self.now
        found = [order for order in self.orders() if order.release <= now]
        found.sort(key=lambda order: (order.appointment, order.sequence))
        return tuple(found)

    def eligible(self) -> tuple[ShippingOrder, ...]:
        """The orders that may be assigned to an area (A-11): issued, not completed and never assigned, by sequence."""
        return tuple(order for order in self.orders() if order.assignment is None)

    def lines(self) -> tuple[ProductionLine, ...]:
        """The production lines, by index."""
        return self._plant.lines

    def batches(self) -> tuple[Batch, ...]:
        """Every batch made so far (P-01, P-02): one for each (order, SKU) pair of the composition of each released
        order, completed ones included; by the order's sequence, then composition order. Each carries its ``state``
        (``pending``, ``assigned``, ``completed``), its ``line`` (None while pending) and its counts ``produced`` and
        ``picked``. An order not yet released has no batch."""
        rank = {id(order): index for index, order in enumerate(self._plant.orders())}
        found = list(self._plant.batches())
        found.sort(key=lambda batch: rank[id(batch.order)])  # stable: composition order within an order
        return tuple(found)

    def ready_pallets(self) -> tuple[Pallet, ...]:
        """The pallets that the lines have finished and that wait on their stands for their pick-up (P-05), by the
        appointment of the order of their batch, then the instant each was ready (:meth:`ready_at`), then the line's
        index. A pallet whose A mission is confirmed waits there until its pick-up too; its position carries the
        mission's exit reservation (``pallet.holder.exit_reserved_by``)."""
        found: list[tuple[float, float, int, Pallet]] = []
        for line in self._plant.lines:
            pallet, batch = line.pallet, line.batch
            if pallet is None or batch is None:  # a line holds its batch while a pallet of it awaits its pick-up
                continue
            found.append((batch.order.appointment, self.ready_at(pallet), line.index, pallet))
        found.sort(key=lambda entry: entry[:3])
        return tuple(entry[3] for entry in found)

    def ready_at(self, pallet: Pallet) -> float:
        """The instant `pallet` was ready: its line created it on its stand at the end of its production (P-05,
        P3-D9), so its creation time."""
        return float(pallet.created_at)

    # Racks and pallets

    def racks(self) -> tuple[Rack, ...]:
        """The racks of the warehouse, by service aisle."""
        return self._plant.racks

    def free_slots(self) -> tuple[Position, ...]:
        """The rack slots that are free and not reserved (K-05), by rack, then index."""
        return tuple(position for rack in self._plant.racks for position in rack.free_positions())

    def level_height(self, position: Position) -> float:
        """The height in metres of the level of the rack slot `position` (K-02); ``ValueError`` for a position that
        is not a slot of the plant's racks."""
        return self._rack_of(position).height(position)

    def entered_at(self, pallet: Pallet) -> float | None:
        """The warehouse entry time of `pallet`, the end of its base drop-off into a rack slot (C-01, K-05); None before
        it."""
        return self._plant.entered_at(pallet)

    # Aisles (W72, W77, G-38)

    def aisle_of(self, position: Position) -> str | None:
        """The id of the aisle zone (``aisle:W<k>``, W72, G-38) that serves the rack slot `position`, or None for a
        position that is not a slot of the plant's racks."""
        rack = position.holder
        if not isinstance(rack, Rack) or not any(rack is known for known in self._plant.racks):
            return None
        return self._plant.aisle_at(rack.aisle_node(rack.vertical(position)))

    def vehicle_aisle(self, agv: AGV) -> str | None:
        """The aisle `agv` is in (W77): the aisle zone of the node its motion goes to while it moves, else of its
        node; None for a vehicle elsewhere or without a node. A vehicle that departs out of an aisle is out of it from
        its departure, when ``AISLE_LEFT`` is raised."""
        motion = agv.motion
        if motion is not None:
            target = motion.get("to")
            return self._plant.aisle_at(target) if isinstance(target, str) else None
        if not agv._has_node():
            return None
        node = agv.current_node
        return None if node is None else self._plant.aisle_at(node)

    def held_aisles(self, agv: AGV) -> frozenset[str]:
        """The aisles held for `agv` (W77, W72's second half: a rule of the reference policies, not of the plant): an
        aisle is held for it while another vehicle of the plant is in it (:meth:`vehicle_aisle`), or while another
        vehicle's confirmed mission, in progress or queued, has its rack service still to do there: an A mission, into a
        slot of the aisle, until it is concluded; a B mission, from a slot of the aisle, until its pallet is picked up.
        A policy that gives `agv` no mission whose rack slot is in one of them keeps at most one active mission per
        aisle; it is asked again at ``AISLE_LEFT``, ``MISSION_REVOKED`` and the triggers of a vehicle's mission
        ending. Two changes free an aisle with no trigger of their own: a ``replace_pallet`` that moves a B mission's
        origin to another aisle frees the first aisle, and a vehicle whose segment out of an aisle stalls (an infinite
        travel time) counts as out of the aisle from the stall, with no departure told; a policy that passed over a
        request for that aisle is asked again only at the next trigger it listens to."""
        held: set[str] = set()
        for fleet in self.fleets():
            for other in fleet.vehicles:
                if other is agv:
                    continue
                aisle = self.vehicle_aisle(other)
                if aisle is not None:
                    held.add(aisle)
                for mission in (other.mission, *other.queue):
                    if mission is None:
                        continue
                    kind = mission_type(mission.origin)
                    if kind == "A" and mission.state not in _A_DONE:
                        aisle = self.aisle_of(mission.destination)
                    elif kind == "B" and mission.state in _B_TO_PICK:
                        aisle = self.aisle_of(mission.origin)
                    else:
                        continue
                    if aisle is not None:
                        held.add(aisle)
        return frozenset(held)

    # Rows (F-34, W83, G-34)

    def row_of(self, position: Position) -> str | None:
        """The id of the lane zone (``lane:SA<g>.<a>:<r>``, G-34) of the row of the staging position `position`, or
        None for a position that is not a position of the plant's staging areas."""
        area = position.holder
        if not isinstance(area, StagingArea) or not any(area is known for known in self._plant.areas):
            return None
        return self._plant.row_at(position.node)

    def vehicle_row(self, agv: AGV) -> str | None:
        """The row `agv` is in (W83): the lane zone of the node its motion goes to while it moves, else of its node
        (a row's access nodes and positions); None for a vehicle elsewhere or without a node. A vehicle that departs out
        of a row is out of it from its departure, when ``ROW_LEFT`` is raised."""
        motion = agv.motion
        if motion is not None:
            target = motion.get("to")
            return self._plant.row_at(target) if isinstance(target, str) else None
        if not agv._has_node():
            return None
        node = agv.current_node
        return None if node is None else self._plant.row_at(node)

    def held_rows(self, agv: AGV) -> frozenset[str]:
        """The rows held for `agv` (F-34, W59, W83: a rule of the reference policies, not of the plant): a row is held
        for it while another vehicle of the plant is in it (:meth:`vehicle_row`), or while another vehicle's mission,
        confirmed and not concluded, in progress or queued, has its staging-side position there: the destination of a B
        mission, the origin of a C mission (a C mission holds its row through its loaded travel to the truck). A policy
        that gives `agv` no mission whose staging-side position is in one of them keeps at most one active mission per
        row, for fleet C as for fleet B; it is asked again at ``ROW_LEFT``, ``MISSION_REVOKED`` and the triggers of a
        vehicle's mission ending. Two changes free a row with no trigger the mission slots listen to: a C mission
        concluded at the truck by a vehicle with a queued follower raises ``VEHICLE_READY``, not ``VEHICLE_IDLE``, and,
        as for :meth:`held_aisles`, a vehicle whose segment out of a row stalls (an infinite travel time) counts as out
        of the row from the stall, with no departure told; a policy that passed over a pallet or a request for that row
        is asked again only at the next trigger it listens to."""
        held: set[str] = set()
        for fleet in self.fleets():
            for other in fleet.vehicles:
                if other is agv:
                    continue
                row = self.vehicle_row(other)
                if row is not None:
                    held.add(row)
                for mission in (other.mission, *other.queue):
                    if mission is None or mission.state in _DONE:
                        continue
                    kind = mission_type(mission.origin)
                    if kind == "B":
                        row = self.row_of(mission.destination)
                    elif kind == "C":
                        row = self.row_of(mission.origin)
                    else:
                        continue
                    if row is not None:
                        held.add(row)
        return frozenset(held)

    def stock(self, sku: SKU) -> tuple[Pallet, ...]:
        """The pallets of `sku` available in the racks (C-03): in a rack slot, with no exit reservation and committed to
        no order; by rack, then slot index."""
        return tuple(
            position.pallet
            for rack in self._plant.racks
            for position in rack.positions
            if position.pallet is not None and position.pallet.sku == sku and self._available(position.pallet)
        )

    def commitment(self, pallet: Pallet) -> ShippingOrder | None:
        """The order `pallet` is committed to (C-04), or None; a pallet stays committed through its delivery."""
        return self._plant.commitment(pallet)

    def commitment_states(self, order: ShippingOrder, sku: SKU | None = None) -> Mapping[CommitmentState, int]:
        """The pallets committed to `order`, of `sku` or of every SKU, counted by state (C-04), with the five keys of
        :data:`COMMITMENT_STATES` in that order: ``in_rack``, in a rack slot awaiting the pick-up of its B mission;
        ``to_staging``, on board a vehicle towards staging; ``in_staging``, in a staging position; ``to_truck``, on
        board towards the truck (its C mission picked it up); ``delivered``, in the truck or gone with it (T-07). A
        pallet leaves a position at the end of its base pick-up and reaches one at the end of its base drop-off (C-02).
        The counts sum to the order's committed count (``order.committed``); a change of state does not count again and
        delivery does not decrement."""
        counts: dict[CommitmentState, int] = dict.fromkeys(COMMITMENT_STATES, 0)
        for pallet in self._plant._committed_to(order):
            if sku is not None and pallet.sku != sku:
                continue
            holder = pallet.holder
            if isinstance(holder, Position):
                owner = holder.holder
                if isinstance(owner, Rack):
                    counts["in_rack"] += 1
                elif isinstance(owner, StagingArea):
                    counts["in_staging"] += 1
            else:  # on board: its mission is B towards staging, or C towards the truck
                mission = getattr(holder, "mission", None)
                kind = None if mission is None else mission_type(mission.origin)
                counts["to_truck" if kind == "C" else "to_staging"] += 1
        skus = (sku,) if sku is not None else tuple({item.id: item for item, _ in order.composition}.values())
        committed = sum(order.committed(item) for item in skus)
        counts["delivered"] = committed - sum(counts.values())  # in a truck, or removed with it
        return MappingProxyType(counts)

    def _available(self, pallet: Pallet) -> bool:
        holder = pallet.holder
        return (
            isinstance(holder, Position)
            and any(holder.holder is rack for rack in self._plant.racks)
            and holder.exit_reserved_by is None
            and self._plant.commitment(pallet) is None
        )

    def ordinal(self, pallet: Pallet) -> int:
        """The creation order of `pallet` over the run, from 1, removed pallets counted: its id is ``pallet-<n>`` with
        ``n`` counted from 0 per environment."""
        return int(pallet.id.rpartition("-")[2]) + 1

    # Staging areas (A-01, A-10 to A-13, A-30 to A-32)

    def areas(self) -> tuple[StagingArea, ...]:
        """The staging areas, by (dock, area)."""
        return self._plant.areas

    def free_areas(self) -> tuple[StagingArea, ...]:
        """The staging areas that hold no order (A-01, A-13), by (dock, area)."""
        plant = self._plant
        return tuple(area for area in plant.areas if plant.order_of(area) is None)

    def order_of(self, area: StagingArea) -> ShippingOrder | None:
        """The order `area` holds, or None for a free area."""
        return self._plant.order_of(area)

    def dock_of(self, area: StagingArea) -> Dock:
        """The dock `area` belongs to (A-01, W111)."""
        return self._plant.dock_of(area)

    def drop_position(self, order: ShippingOrder) -> Position | None:
        """The position the next B mission of `order` may drop off at (A-31): the first expected position of its
        sequence, in its open column, whose drop-off for the order has not happened (so neither used nor holding its
        pallet) and that is not reserved; None before the assignment, and when every such position of the open column
        is reserved or done (the next column opens only by the order's history)."""
        column = order.open_column
        if column is None:
            return None
        for position in order.expected:
            if order.column(position) == column and not order.dropped(position):
                if position.state is PositionState.FREE:
                    return position
        return None

    def pick_pallets(self, order: ShippingOrder) -> tuple[Pallet, ...]:
        """The pallets a C mission of `order` may pick now (A-33): those in the expected positions of its pick column,
        not yet picked and without an exit reservation, by decreasing row; empty before the assignment and once every
        pick-up has happened. A pallet of the column still to arrive is not listed."""
        column = order.pick_column
        if column is None:
            return ()
        found: list[Pallet] = []
        for position in order.expected:  # rows 3, 2, 1 in each column
            pallet = position.pallet
            if (
                order.column(position) == column
                and pallet is not None
                and not order.picked(position)
                and position.exit_reserved_by is None
                and self._plant.commitment(pallet) is order
            ):
                found.append(pallet)
        return tuple(found)

    # Docks and trucks (T-01 to T-04)

    def docks(self) -> tuple[Dock, ...]:
        """The docks, by index; ``dock.truck`` is the truck at each, or None."""
        return self._plant.docks

    def dock_queue(self, dock: Dock) -> tuple[ShippingOrder, ...]:
        """The orders of the queue of `dock` (T-02) whose truck has not entered, in assignment sequence order: the
        first is the only one admission considers (T-03)."""
        return tuple(order for order in self._plant.dock_queue(dock) if order.entered_at is None)

    def yard(self) -> tuple[ShippingOrder, ...]:
        """The orders whose truck has arrived and not entered (T-01), by arrival, then sequence."""
        return self._plant.yard()

    def truck_position(self, order: ShippingOrder) -> Position | None:
        """The first free, unreserved position of the truck of `order` (T-04); None when its truck is not at its dock
        or is full."""
        truck = order.truck
        if truck is None:
            return None
        for position in truck.positions:
            if position.state is PositionState.FREE:
                return position
        return None

    # Vehicles

    def fleet_of(self, role: Literal["A", "B", "C"]) -> Fleet:
        """The fleet that serves `role` (F-02): the AB fleet for A and B under shared management."""
        return self._plant.fleet_of(role)

    def free_vehicles(self, fleet: Fleet) -> tuple[AGV, ...]:
        """The free vehicles of `fleet` (§15): no mission in progress and none queued, not destined to charge (a
        charge from its decision until the vehicle leaves the station, F-15), and idle or on a rest or make-way move
        (F-14); in the fleet's order, the order of the vehicles' indices (§15 breaks ties by the smaller index). A
        vehicle without a node is left out, as from ``idle_vehicles``."""
        return tuple(
            agv
            for agv in fleet.vehicles
            if not agv.queue
            and not fleet.charging(agv)
            and (fleet.moving(agv) or not fleet.busy(agv))
            and agv._has_node()
        )

    def dedication(self, agv: AGV) -> Truck | None:
        """The truck the C vehicle `agv` is dedicated to (F-03), or None: always None under shared management of
        fleet C."""
        return self._plant.dedication(agv)

    def dedicated_to(self, truck: Truck) -> AGV | None:
        """The C vehicle dedicated to `truck` (F-03), or None: always None under shared management of fleet C."""
        return self._plant.dedicated_to(truck)

    def start_node(self, agv: AGV, *, pick_up: Position | None = None) -> Node:
        """Where the next travel of `agv` starts (``View.node``): for a vehicle on a rest or make-way move, the node at
        which an interrupt now would bring it to rest, otherwise its node. With `pick_up`, where a mission that picks
        up there would start: a move does not come to rest on a junction of the row that the mission's first travel
        enters while its route has a later node (W69)."""
        return self.node(agv, pick_up=pick_up)

    # Lengths

    def distance(self, origin: Node | Position, destination: Node | Position, *, loaded: bool = False) -> float:
        """The length of the shortest route from `origin` to `destination` over the plant's network, ignoring vehicles;
        ``inf`` without one, 0 from a node to itself.

        Positions stand for their nodes and the route is composed with the rows' paths as a travel composes a leg
        (:func:`~simulatte.intralogistics.lanes.lane_route`), with the view's conventions for `loaded`: an origin
        position is left after a drop-off when `loaded` is false and after a pick-up when it is true, and a
        destination position is reached to pick up when `loaded` is false and to drop off when it is true. A node of a
        row given as a node, at either end, has no route, as for ``route_cost`` (a route enters or leaves a row only by
        a position's approach). The network never changes (W16), so each answer is kept, by its nodes and in-row paths:
        a second call for the same route asks no router."""
        start = origin.node if isinstance(origin, Position) else origin
        goal = destination.node if isinstance(destination, Position) else destination
        if start == goal:
            return 0.0
        head = (
            origin.holder.approach(origin, "pick_up" if loaded else "drop_off")[::-1]
            if isinstance(origin, Position)
            else ()
        )
        tail = (
            destination.holder.approach(destination, "drop_off" if loaded else "pick_up")
            if isinstance(destination, Position)
            else ()
        )
        key = (start, goal, head, tail)
        known = self._distances.get(key)
        if known is None:
            known = self._distances[key] = self._distance(start, goal, head, tail)
        return known

    def _distance(self, start: Node, goal: Node, head: tuple[Node, ...], tail: tuple[Node, ...]) -> float:
        fleet = self._plant.fleets[0]
        lane_nodes = fleet.executor.lane_nodes
        if (start in lane_nodes and not head) or (goal in lane_nodes and not tail):
            return math.inf  # a node of a row that no approach reaches or leaves
        request = RouteRequest(None, start, goal, 0.0)
        route = lane_route(
            self._distance_router,
            fleet.traffic_controller.view,
            request,
            lane_nodes=lane_nodes,
            head=head,
            tail=tail,
        )
        return math.inf if route is None else fleet.graph.path_length(route.nodes)

    def route_length(
        self, agv: AGV, origin: Node | Position, destination: Node | Position, *, loaded: bool = False
    ) -> float:
        """The length of the route the fleet's router gives `agv` from `origin` to `destination`, composed as
        :meth:`~simulatte.intralogistics.view.View.route_cost` composes it (from the vehicle's own node in a row, the
        way out it entered by), asked with no load weight; ``inf`` without a route. A vehicle whose battery is empty
        fails the run here, as with ``route_cost``."""
        route = self._route(agv, origin, destination, 0.0, "travel", loaded)
        if route is None:
            return math.inf
        return self._fleet(agv).graph.path_length(route.nodes)

    # Helpers

    def storage(self, pallet: Pallet) -> tuple[Position, ...]:
        """The rack slots the storage slot proposes for `pallet`, best first (F-24); empty without a storage slot.

        Every answer must be a free, unreserved slot of the plant's racks, given once; otherwise the slot's answer is
        an invalid decision: ``InvalidDecision("not_a_free_slot", slot="storage")``, which fails the run in a round.
        The answer reserves nothing (P3-D13), and the coordinator records it for the diagnosis of the round."""
        plant = self._plant
        slot = getattr(plant.controller, "storage", None)
        if slot is None:
            return ()
        answers = tuple(slot.choose(self, pallet))
        plant._helper_asked("storage", pallet.id, answers)
        racks = plant.racks
        seen: set[int] = set()
        for answer in answers:
            if not isinstance(answer, Position) or not any(answer.holder is rack for rack in racks):
                raise InvalidDecision(
                    "not_a_free_slot", f"the storage slot answered {_shown(answer)}, not a rack slot", slot="storage"
                )
            if answer.state is not PositionState.FREE:
                raise InvalidDecision(
                    "not_a_free_slot",
                    f"the storage slot answered {answer.id}, which is {answer.state.value}",
                    slot="storage",
                )
            if id(answer) in seen:
                raise InvalidDecision("not_a_free_slot", f"the storage slot answered {answer.id} twice", slot="storage")
            seen.add(id(answer))
        return answers

    def retrieval(self, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        """The pallets of `sku` the retrieval slot proposes for `order`, best first (F-24); empty without a retrieval
        slot.

        Every answer must be a pallet available in the racks (:meth:`stock`), given once, and of `sku`; otherwise the
        slot's answer is an invalid decision: ``InvalidDecision("pallet_not_available" | "wrong_sku",
        slot="retrieval")``, which fails the run in a round. The answer reserves and commits nothing, chooses no area
        and no vehicle (F-24), and the coordinator records it for the diagnosis of the round."""
        plant = self._plant
        slot = getattr(plant.controller, "retrieval", None)
        if slot is None:
            return ()
        answers = tuple(slot.choose(self, order, sku))
        plant._helper_asked("retrieval", f"{order.id}/{sku.id}", answers)
        seen: set[int] = set()
        for answer in answers:
            if not isinstance(answer, Pallet) or not self._available(answer):
                raise InvalidDecision(
                    "pallet_not_available",
                    f"the retrieval slot answered {_shown(answer)}, not a pallet available in the racks",
                    slot="retrieval",
                )
            if id(answer) in seen:
                raise InvalidDecision(
                    "pallet_not_available", f"the retrieval slot answered {answer.id} twice", slot="retrieval"
                )
            if answer.sku != sku:
                raise InvalidDecision(
                    "wrong_sku",
                    f"the retrieval slot answered {answer.id} of SKU {answer.sku.id} for SKU {sku.id}",
                    slot="retrieval",
                )
            seen.add(id(answer))
        return answers

    def _rack_of(self, position: Position) -> Rack:
        for rack in self._plant.racks:
            if position.holder is rack:
                return rack
        raise ValueError(f"{position.id} is not a slot of the plant's racks")


def _shown(value: object) -> str:
    ident = getattr(value, "id", None)
    return repr(ident if isinstance(ident, str) else value)


_FORBIDDEN = frozenset({"env", "coordinator"})
_REFLECTION = frozenset({"vars", "attrgetter", "methodcaller", "__import__", "eval", "exec", "globals", "locals"})


def forbidden_reads(source: str) -> list[str]:
    """The reads in `source`, the Python text of a policy module, that W80 puts outside the benchmark, each as
    ``"line <n>: <what>"``: an attribute ``env`` or ``coordinator`` (every holder the view returns has a public
    ``env``, and ``view.areas()[0].env.rng("demand.deviation")`` is the stream of the arrival deviations); an
    attribute whose name starts with ``_``, but on ``self``, ``super()`` or ``type(self)``; a ``getattr`` of such a
    name or of a computed one; and a name that reads attributes by a computed name (``vars``, ``attrgetter``,
    ``eval`` and the like). It sees direct forms only: ``self`` is exempt by its name, and what a helper of another
    module or a method of a returned object reads is not seen, nor an environment or coordinator the policy was given
    and keeps under another name (``self._env.rng(...)``), an alias of ``getattr`` or of ``operator.attrgetter``,
    ``inspect.getattr_static`` or a ``match`` class pattern, so an empty list is no proof. Text that does not parse
    raises ``SyntaxError``. The reference policies pass it."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr":
            name = node.args[1] if len(node.args) >= 2 else None
            if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
                found.append(f"line {node.lineno}: getattr with a computed name")
            elif name.value.startswith("_") or name.value in _FORBIDDEN:
                found.append(f"line {node.lineno}: getattr(..., {name.value!r})")
        elif isinstance(node, ast.Name) and node.id in _REFLECTION:
            found.append(f"line {node.lineno}: {node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr in _FORBIDDEN or node.attr in _REFLECTION:
                found.append(f"line {node.lineno}: attribute {node.attr}")
            elif node.attr.startswith("_") and not _own(node.value):
                found.append(f"line {node.lineno}: attribute {node.attr} of {ast.unparse(node.value)}")
    return found


def _own(owner: ast.expr) -> bool:
    """``self``, ``super()`` and ``type(self)``: the policy's own object and class."""
    if isinstance(owner, ast.Name):
        return owner.id == "self"
    if isinstance(owner, ast.Call) and isinstance(owner.func, ast.Name):
        if owner.func.id == "super":
            return not owner.args
        if owner.func.id == "type":
            return len(owner.args) == 1 and isinstance(owner.args[0], ast.Name) and owner.args[0].id == "self"
    return False
