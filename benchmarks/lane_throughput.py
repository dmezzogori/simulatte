"""The cost of a closed row (plan 2, Task 27; design §12): throughput of one staging area whose rows are lanes.

Run from the repository root:
  uv run --all-extras python benchmarks/lane_throughput.py --hours 8

One area of 3 rows by 11 columns with ``loop`` aisles: the graph of ``tests.intralogistics.lane_support.lane_graph``
(one-way aisles with return aisles, every arc a whole number of metres) with its lane zones, plus a spur of 1 m off each
return aisle's bottom node, ``HB`` beside ``SRB`` and ``HC`` beside ``ERB``, each the node of a parking area of its
fleet with a place per vehicle, where the fleet's vehicles start. Every vehicle runs at 1 m/s with load and unload
times of 1 s (``LANE_TYPE``). An endless source on ``SRC`` feeds the drop-off fleet ``B`` (entering rows from the start
side); an endless sink on ``SNK`` takes the pick-up fleet ``C``'s pallets (entering rows from the end side). The
controller written here is
the plant's sequence in miniature: a drop-off goes to the free position of greatest column that the area lets it reach
(``check_reachable``), ties by row, so the area fills from the column farthest from the drop-off side, three rows per
column; a column is released to the pick-up fleet once all its three positions hold a pallet, and a pick-up takes the
pallet of greatest column among the released columns that the area lets it reach, ties by row, so the area empties
from the column nearest the pick-up side; a column is no longer released once it is empty. A vehicle gets its next
mission as soon as one can be given: when it is idle, or while it is on a rest move with nothing queued (the mission
pre-empts the move where the vehicle comes to rest, D5, W47), so a trip to park does not keep a vehicle from work. The
rest slot is ``NearestParking``, so a vehicle with nothing to do parks on its fleet's spur and leaves the aisles free
(with ``StayInPlace`` a vehicle left on the top of an aisle closes the other fleet's way round, and the miniature world
has no other node to make way to).

``--vehicles`` vehicles per fleet (default 1 to 4), each under ``ReservationController`` with ``WaitOnly``, with
``StandardTrafficPolicy``, and under ``FreeFlowController`` (which enforces nothing: no row is ever closed, vehicles
overlap), for ``--hours`` simulated hours. A run that neither reaches its horizon nor fails within ``STEPS_PER_HOUR``
SimPy steps per simulated hour is reported as not ended, and the exit status is then 1.

Per configuration: the pallets picked up from the area per simulated hour run; the mean drop-off and pick-up mission
times (confirmation to conclusion, missions concluded); over the missions concluded, the mean and 95th percentile
(nearest rank) of the time each spent in traffic waits for a row (a wait whose claim needs a row's zone that another
vehicle holds; the claim onto a junction always carries the zone, held or not) and of the time it spent in every other
traffic wait; the parking moves of each fleet (rest moves to its spur, pre-empted ones included); the share of the time
run that each row's zone was held (closed to others; under free flow, the share of time a vehicle stood on the row's
nodes); the failures by kind with their time; the time of the last conclusion and the vehicles still in a traffic wait
at the end, so that a run that jams without failing (under ``WaitOnly`` a wait behind an idle vehicle is stuck, not a
deadlock) shows. A run that fails is measured up to its failure.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import math
import os
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulatte.environment import Environment  # noqa: E402
from simulatte.failures import RunFailure  # noqa: E402
from simulatte.intralogistics.agv import AGV  # noqa: E402
from simulatte.intralogistics.buffer import Buffer  # noqa: E402
from simulatte.intralogistics.control import Assign, Controller, Trigger  # noqa: E402
from simulatte.intralogistics.coordinator import Coordinator  # noqa: E402
from simulatte.intralogistics.events import (  # noqa: E402
    AgvMoveEnded,
    AgvRouted,
    AgvMoveStarted,
    MissionConcluded,
    MissionConfirmed,
    PalletMoved,
    TrafficReleased,
    TrafficReserved,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import Fleet  # noqa: E402
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node  # noqa: E402
from simulatte.intralogistics.pallet import PositionState  # noqa: E402
from simulatte.intralogistics.parking import ParkingArea  # noqa: E402
from simulatte.intralogistics.policies import NearestParking  # noqa: E402
from simulatte.intralogistics.reservation import ReservationController  # noqa: E402
from simulatte.intralogistics.staging import StagingArea  # noqa: E402
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly  # noqa: E402
from simulatte.layout import Explicit  # noqa: E402
from tests.intralogistics.lane_support import LANE_TYPE, lane_graph, lane_zones, position_id  # noqa: E402
from tests.intralogistics.pallet_support import SKU_A  # noqa: E402
from tests.intralogistics.lane_worlds import StepLimit, bounded  # noqa: E402

ROWS, COLUMNS = 3, 11
CONTROLLERS = ("wait_only", "standard", "free")
STEPS_PER_HOUR = 1_000_000
"""The bound of SimPy steps per simulated hour; an hour of the busiest configuration takes well under a tenth."""
MAX_VEHICLES = 4
"""The most vehicles per fleet."""


class World:
    """The benchmark's world: the area, the endless source and sink, and the two fleets by name."""

    def __init__(self, area: StagingArea, source: Buffer, sink: Buffer, fleets: dict[str, Fleet]) -> None:
        self.area = area
        self.source = source
        self.sink = sink
        self.fleets = fleets


def build(env: Environment, vehicles: int, controller: str) -> World:
    """The world of the module docstring with `vehicles` vehicles per fleet under `controller`; nothing activated."""
    base = lane_graph(ROWS, COLUMNS, "loop")
    nodes = {node.id: node for node in base.nodes}
    arcs = [Arc(source, target, bidirectional=False) for source in base.nodes for target, _ in base.outgoing(source)]
    for name, beside, dx in (("HB", "SRB", -1.0), ("HC", "ERB", 1.0)):
        near = nodes[beside]
        nodes[name] = Node(name, near.x + dx, near.y)
        arcs += [Arc(near, nodes[name], bidirectional=False), Arc(nodes[name], near, bidirectional=False)]
    env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs), zones=lane_zones(ROWS, COLUMNS, "lane")))
    ref = env.layout.node
    area = StagingArea(
        env=env,
        name="AREA",
        rows=[[ref(position_id(row, column)) for column in range(COLUMNS)] for row in range(ROWS)],
        access=[(ref(f"SA{row}"), ref(f"EA{row}")) for row in range(ROWS)],
        pitch=(1.0, 1.0),
        margin=(0.25, 0.25),
        heading=0.0,
    )
    source = Buffer(env=env, name="source", node=ref("SRC"), capacity=vehicles, source=[SKU_A])
    sink = Buffer(env=env, name="sink", node=ref("SNK"), capacity=vehicles, sink=True)
    traffic = None
    if controller != "free":
        policy = WaitOnly() if controller == "wait_only" else StandardTrafficPolicy()
        traffic = ReservationController(env=env, graph=env.layout.graph(), policy=policy)
    fleets = {}
    for name, home in (("B", "HB"), ("C", "HC")):
        parking = ParkingArea(env=env, name=f"park_{name}", node=ref(home), capacity=vehicles)
        members = [
            AGV(env=env, agv_type=LANE_TYPE, agv_id=f"{name}-{index}", initial_node=ref(home))
            for index in range(vehicles)
        ]
        for agv in members:
            parking.arrive(agv)  # it starts parked
        fleets[name] = Fleet(
            env=env,
            graph=env.layout.graph(),
            vehicles=members,
            traffic_controller=traffic,
            parking_areas=[parking],
            name=name,
        )
    world = World(area, source, sink, fleets)
    Coordinator(
        env=env,
        fleets=list(fleets.values()),
        controller=Controller(dispatch=Sequence(world), rest=NearestParking()),
        name="coordinator",
    )
    return world


class Sequence:
    """The dispatch slot of the benchmark (see the module docstring)."""

    listens = frozenset({Trigger.VEHICLE_IDLE, Trigger.POSITION_FREED, Trigger.POSITION_FILLED, Trigger.PALLET_CREATED})

    def __init__(self, world: Any) -> None:
        self.world = world
        self.released: set[int] = set()

    @staticmethod
    def _available(view: Any, fleet: Any) -> list[Any]:
        """The fleet's vehicles that may take a mission now: idle, or on a rest move with nothing queued, which the
        mission pre-empts where the vehicle comes to rest (D5, W47); by id."""
        moving = [agv for agv in view.moving_vehicles(fleet) if not view.queue(agv)]
        return sorted((*view.idle_vehicles(fleet), *moving), key=lambda agv: agv.id)

    def decide(self, view: Any) -> Assign | None:
        w = self.world
        area = w.area
        for column in range(COLUMNS):
            positions = [area.position(row, column) for row in range(ROWS)]
            if all(p.state is PositionState.OCCUPIED for p in positions):
                self.released.add(column)
            elif all(p.pallet is None for p in positions):
                self.released.discard(column)
        for agv in self._available(view, w.fleets["B"]):
            pallet = next(
                (p.pallet for p in w.source.positions if p.pallet is not None and p.exit_reserved_by is None), None
            )
            if pallet is None:
                break
            for column in reversed(range(COLUMNS)):
                for row in range(ROWS):
                    position = area.position(row, column)
                    if position.state is PositionState.FREE and self._reaches(view, agv, pallet, position, "drop_off"):
                        return Assign(pallet, position, agv)
        for agv in self._available(view, w.fleets["C"]):
            destination = view.first_free(w.sink, agv)
            if destination is None:
                break
            for column in sorted(self.released, reverse=True):
                for row in range(ROWS):
                    position = area.position(row, column)
                    pallet = position.pallet
                    if pallet is None or position.exit_reserved_by is not None:
                        continue
                    if self._reaches(view, agv, pallet, destination, "pick_up", origin=position):
                        return Assign(pallet, destination, agv)
        return None

    def _reaches(self, view: Any, agv: Any, pallet: Any, destination: Any, operation: str, origin: Any = None) -> bool:
        """Whether the area lets `agv` serve its position and the view has both legs' routes."""
        area = self.world.area
        position = destination if operation == "drop_off" else origin
        if area.check_reachable(position, agv, operation) is not None:
            return False
        start = pallet.holder
        if not math.isfinite(view.route_cost(agv, view.node(agv), start, loaded=False)):
            return False
        weight = float(pallet.sku.weight)
        return math.isfinite(view.route_cost(agv, start, destination, load_weight=weight, loaded=True))


def run(vehicles: int, controller: str, hours: float) -> dict[str, Any]:
    """One configuration: its measures (see the module docstring)."""
    env = Environment(seed=0, log_level="CRITICAL")
    horizon = hours * 3600.0
    with env:
        world = build(env, vehicles, controller)
        zones = {f"lane:{row}": row for row in range(ROWS)}
        row_of = {f"SA{r}": r for r in range(ROWS)} | {f"EA{r}": r for r in range(ROWS)}
        row_of.update((f"P{r}_{c}", r) for r in range(ROWS) for c in range(COLUMNS))
        junction = {f"SJ{r}" for r in range(ROWS)} | {f"EJ{r}" for r in range(ROWS)}
        confirmed: dict[str, tuple[float, str]] = {}  # mission -> (time, kind)
        mission_of: dict[str, str] = {}  # vehicle -> mission in progress
        mission_waits: dict[str, list[float]] = {}  # mission -> [time waited for a row, time waited otherwise]
        waiting: dict[str, tuple[float, int]] = {}  # vehicle -> (start of its open wait, 0 for a row, 1 otherwise)
        times: dict[str, list[float]] = {"drop_off": [], "pick_up": []}
        waited: list[list[float]] = [[], []]  # per mission concluded: time waited for a row, time waited otherwise
        parked = {"HB": 0, "HC": 0}
        holders: dict[int, set[str]] = {row: set() for row in range(ROWS)}
        inside: dict[int, set[str]] = {row: set() for row in range(ROWS)}
        closed = dict.fromkeys(range(ROWS), 0.0)
        since: dict[int, float] = {}
        moving: dict[str, tuple[str, str]] = {}
        picked = [0]
        last_conclusion = [0.0]

        def mark(row: int, t: float) -> None:
            busy = holders[row] if controller != "free" else inside[row]
            if busy and row not in since:
                since[row] = t
            elif not busy and row in since:
                closed[row] += t - since.pop(row)

        def on(event: Any) -> None:
            t = float(event.t)
            if isinstance(event, MissionConfirmed):
                kind = "drop_off" if event.destination.startswith("AREA/") else "pick_up"
                confirmed[event.mission] = (t, kind)
                mission_of[event.agv] = event.mission
            elif isinstance(event, MissionConcluded):
                start, kind = confirmed.pop(event.mission)
                times[kind].append(t - start)
                last_conclusion[0] = t
                for kind_index, value in enumerate(mission_waits.pop(event.mission, [0.0, 0.0])):
                    waited[kind_index].append(value)
                mission_of.pop(event.agv, None)
            elif isinstance(event, PalletMoved) and event.source.startswith("AREA/"):
                picked[0] += 1
            elif isinstance(event, TrafficWaitStarted):
                # a wait for a row: its claim needs a row's zone that another vehicle holds (the claim onto a junction
                # always carries the zone, held or not)
                row_wait = any(r in zones and holders[zones[r]] - {event.agv} for r in event.resources)
                waiting[event.agv] = (t, 0 if row_wait else 1)
            elif isinstance(event, TrafficWaitEnded) and event.agv in waiting:
                start, kind_index = waiting.pop(event.agv)
                mission = mission_of.get(event.agv)
                if mission is not None:
                    mission_waits.setdefault(mission, [0.0, 0.0])[kind_index] += t - start
            elif isinstance(event, AgvRouted) and event.reason == "rest" and event.destination in parked:
                parked[event.destination] += 1
            elif isinstance(event, TrafficReserved | TrafficReleased):
                for resource in event.resources:
                    if resource in zones:
                        row = zones[resource]
                        (holders[row].add if isinstance(event, TrafficReserved) else holders[row].discard)(event.agv)
                        mark(row, t)
            elif isinstance(event, AgvMoveStarted):
                moving[event.agv] = (event.from_node, event.to_node)
                if event.from_node in junction and event.to_node in row_of:  # into a row
                    inside[row_of[event.to_node]].add(event.agv)
                    mark(row_of[event.to_node], t)
            elif isinstance(event, AgvMoveEnded):
                source, target = moving.pop(event.agv, (None, None))
                if target in junction and source in row_of and event.node == target:  # out of a row
                    inside[row_of[source]].discard(event.agv)
                    mark(row_of[source], t)

        env.bus.subscribe(on, "*")
        env.activate()
        steps = bounded(env, int(STEPS_PER_HOUR * hours))
        failure = None
        ended = True
        started = time.perf_counter()
        try:
            env.run(until=horizon)
        except RunFailure as error:
            failure = (error.kind, float(env.now))
        except StepLimit:
            ended = False
        now = float(env.now)
        for row in list(since):
            closed[row] += now - since.pop(row)
        row_waits, other_waits = sorted(waited[0]), sorted(waited[1])
        return {
            "parking moves": (parked["HB"], parked["HC"]),
            "other wait mean": _mean(other_waits),
            "other wait p95": _p95(other_waits),
            "waiting": sum(agv.wait is not None for fleet in world.fleets.values() for agv in fleet.vehicles),
            "last": last_conclusion[0],
            "vehicles": vehicles,
            "controller": controller,
            "hours run": now / 3600.0,
            "pallets per hour": picked[0] / (now / 3600.0) if now > 0 else 0.0,
            "drop-off time": _mean(times["drop_off"]),
            "pick-up time": _mean(times["pick_up"]),
            "missions": len(times["drop_off"]) + len(times["pick_up"]),
            "lane wait mean": _mean(row_waits),
            "lane wait p95": _p95(row_waits),
            "closed": [closed[row] / now if now > 0 else 0.0 for row in range(ROWS)],
            "failure": failure,
            "ended": ended,
            "steps": steps[0],
            "seconds": time.perf_counter() - started,
        }


def _mean(values: list[float]) -> float:
    return math.fsum(values) / len(values) if values else 0.0


def _p95(ordered: list[float]) -> float:
    """The 95th percentile of sorted `ordered`, nearest rank; 0 for none."""
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)] if ordered else 0.0


def _run(args: tuple[int, str, float]) -> dict[str, Any]:
    return run(*args)


def main(argv: list[str] | None = None) -> int:
    """Run every configuration and print the table; the exit status is 1 when a run did not end."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hours", type=float, default=8.0, help="simulated hours per configuration")
    parser.add_argument("--vehicles", type=int, nargs="+", default=[1, 2, 3, 4], help="vehicles per fleet")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2), help="worker processes")
    args = parser.parse_args(argv)
    if any(not 1 <= n <= MAX_VEHICLES for n in args.vehicles):
        parser.error(f"--vehicles: each value must be from 1 to {MAX_VEHICLES}")
    if not args.hours > 0:
        parser.error("--hours must be positive")
    configurations = [(n, controller, args.hours) for n in args.vehicles for controller in CONTROLLERS]
    started = time.perf_counter()
    if args.jobs == 1:
        rows = [run(*configuration) for configuration in configurations]
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(_run, configurations))
    print(
        f"one area of {ROWS} by {COLUMNS}, loop aisles, {args.hours:g} simulated hours per configuration, "
        f"{time.perf_counter() - started:.0f} s, jobs {args.jobs}"
    )
    print(
        "vehicles per fleet | controller | hours run | pallets per hour | mean drop-off s | mean pick-up s | "
        "missions | row wait mean s | row wait p95 s | other wait mean s | other wait p95 s | "
        "parking moves B, C | rows closed (share of time) | last conclusion s | waiting at the end | failures | "
        "steps | wall s"
    )
    failures: Counter[str] = Counter()
    for row in rows:
        failure = "none" if row["failure"] is None else f"{row['failure'][0]} at {row['failure'][1]:.1f} s"
        if row["failure"] is not None:
            failures[row["failure"][0]] += 1
        if not row["ended"]:
            failure = "did not end"
        closed = ", ".join(f"{share:.3f}" for share in row["closed"])
        print(
            f"{row['vehicles']} | {row['controller']} | {row['hours run']:.3f} | {row['pallets per hour']:.1f} | "
            f"{row['drop-off time']:.1f} | {row['pick-up time']:.1f} | {row['missions']} | "
            f"{row['lane wait mean']:.1f} | {row['lane wait p95']:.1f} | {row['other wait mean']:.1f} | "
            f"{row['other wait p95']:.1f} | {row['parking moves'][0]}, {row['parking moves'][1]} | {closed} | "
            f"{row['last']:.0f} | "
            f"{row['waiting']} | {failure} | {row['steps']} | "
            f"{row['seconds']:.0f}"
        )
    print("failures by kind: " + (", ".join(f"{kind} {n}" for kind, n in sorted(failures.items())) or "none"))
    return 0 if all(row["ended"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
