"""A 100-AGV, 2,500-node benchmark world with one-way aisles, and the runner that measures it.

The world is a ``grid`` x ``grid`` lattice (50 x 50: 2,500 nodes, 3 m apart). Aisles (rows) and cross-aisles
(columns) are one-way and alternate in direction, so no two vehicles meet head on along a lane. The outer lanes form
a ring, which makes the network strongly connected for an even ``grid``. Every warehouse bay, parking area and
charging station hangs off the lattice on a two-way spur of one node: warehouses of four bays along the border
(three per side at 50 x 50), eight parking areas and six charging stations inside. Orders between warehouses arrive
as a seeded Poisson stream. The network is declared once, through ``env.layout.set_network(Explicit(...))``.

``rate`` is orders per AGV per hour. The default, 11, is the largest rate that seed 1's fleet sustains under reservation
control less one step: in 8-hour runs (seed 1, ``cross_every`` 1) the pending queue stayed at or below 20 at the end of
every simulated hour at rates 10 to 12 and reached 325 at the end of the fourth hour, and 684 at the end, at rate 13
(rate 12 was run on seed 1 only). At 11, seeds 1 to 3 kept up for 8 hours, and seed 1's fleet is busy 0.73 of the time
under reservation control (0.73 to 0.78 over seeds 1 to 5) and 0.43 in free flow (the utilization the runner prints,
which counts empty trips to parking and chargers and traffic waits as busy).
``cross_every`` spaces the cross-aisles: 1 makes every column one, 7 only every seventh (and the last), which leaves
long aisles between them.

Command line (run from the repository root)::

    uv run --all-extras python benchmarks/large_fleet.py --until 28800 --slice 600 --digest

The run advances in slices of ``--slice`` simulated seconds and prints one line per slice. It stops at ``--until``
or when ``--budget`` wall seconds have passed (checked after each slice, and enforced by an alarm inside a slice
where the platform has one); the exit status is then 1. With ``--digest`` the fingerprint of the run so far is
printed after every slice and at the end, so one run cut short gives the fingerprint at each slice it completed.
It is a measurement, not a CI gate (spec P9); ``tests/intralogistics/test_large_fleet_benchmark.py`` runs a
few simulated minutes of a small world for the code path.
"""

from __future__ import annotations

import argparse
import cProfile
import dataclasses
import os
import random
import re
import signal
import sys
import time
from collections.abc import Sequence
from typing import Any

from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    SKU,
    AGVType,
    ChargingStation,
    FleetCoordinator,
    ParkingArea,
    ReservationController,
    TrapezoidalProfile,
    Warehouse,
)
from simulatte.intralogistics import routing
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.events import AgvRouted, TrafficDeadlock, TrafficWaitEnded, TrafficWaitStarted
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.order import OrderStatus, TransferOrder
from simulatte.intralogistics.traffic import FreeFlowController, TrafficController
from simulatte.layout import Explicit
from simulatte.rng import derive_seed

DEFAULT_RATE = 11.0
"""Orders per AGV per hour."""

WAREHOUSES_PER_SIDE = 3
"""Warehouses along each side of the border, at most (a small grid has fewer: one per 12 nodes of side)."""
SPACING = 3.0
"""Distance between neighbouring lattice nodes, in metres."""

CONTROLLERS = ("reservation", "free")
ROUTERS = ("default", "astar", "fastest", "congestion")

_PARKING_AT = [(fx, fy) for fy in (0.3, 0.7) for fx in (0.2, 0.4, 0.6, 0.8)]  # eight areas, as fractions of the side
_CHARGERS_AT = [(0.1, 0.5), (0.9, 0.5), (0.5, 0.1), (0.5, 0.9), (0.35, 0.5), (0.65, 0.5)]  # six stations
_PARKING_CAPACITY = 5
_CHARGER_SLOTS = 2
_BATTERY = 10000.0
_RECHARGE_RATE = 30.0  # energy units (metres of travel) per second


def _full_speed(level: float) -> float:
    """Speed does not depend on the battery level (the default scales speed with the level)."""
    return 1.0


def _fast_recharge(current: float, target: float) -> float:
    return (target - current) / _RECHARGE_RATE


def _lattice_id(i: int, j: int) -> str:
    return f"n{i:03d}_{j:03d}"


def _make_router(name: str) -> routing.Router | None:
    if name == "default":
        return None  # the coordinator's own default
    if name == "astar":
        return routing.ShortestDistanceRouter("astar")
    if name == "fastest":
        return routing.FastestRouter()
    if name == "congestion":
        return routing.CongestionAwareRouter()
    raise ValueError(f"router must be one of {', '.join(ROUTERS)}, got {name!r}")


@dataclasses.dataclass(frozen=True)
class World:
    """What `build_world` built; `orders` grows as the stream submits them."""

    env: Environment
    fleet: FleetCoordinator
    traffic: TrafficController
    agvs: list[AGV]
    warehouses: list[Warehouse]
    orders: list[TransferOrder]
    nodes: int
    arcs: int


def build_world(
    env: Environment,
    *,
    grid: int = 50,
    agvs: int = 100,
    rate: float = DEFAULT_RATE,
    cross_every: int = 1,
    controller: str = "reservation",
    router: str = "default",
    seed: int = 1,
) -> World:
    """Build the world on `env` and start its order stream; `rate` is orders per AGV per hour.

    `seed` draws the starting nodes and charges of the AGVs and the order stream, through streams derived from it
    (`simulatte.rng.derive_seed`), so the world is the same in every process and on every machine. The environment's
    own seed is its caller's.
    """
    if grid < 12 or grid % 2:
        raise ValueError(f"grid must be even and at least 12, got {grid}")
    if cross_every < 1:
        raise ValueError(f"cross_every must be at least 1, got {cross_every}")
    columns = sorted({*range(0, grid, cross_every), grid - 1})
    if len(columns) % 2:
        raise ValueError(
            f"cross_every {cross_every} on a grid of {grid} gives {len(columns)} cross-aisles; an odd number leaves "
            "the outer lanes without a ring and the network not strongly connected"
        )
    if controller not in CONTROLLERS:
        raise ValueError(f"controller must be one of {', '.join(CONTROLLERS)}, got {controller!r}")
    sp = SPACING
    nodes: dict[str, Node] = {}
    for i in range(grid):
        for j in range(grid):
            nodes[_lattice_id(i, j)] = Node(_lattice_id(i, j), sp * i, sp * j)

    # Aisles run along i, in +i on even j and -i on odd j; cross-aisles run along j, in -j on even i and +j on odd i.
    # For an even grid the outer lanes then form a ring, which makes the network strongly connected.
    arcs: list[Arc] = []
    rank = {column: r for r, column in enumerate(columns)}
    for i in range(grid):
        for j in range(grid):
            if i + 1 < grid:
                a, b = nodes[_lattice_id(i, j)], nodes[_lattice_id(i + 1, j)]
                arcs.append(Arc(a, b, bidirectional=False) if j % 2 == 0 else Arc(b, a, bidirectional=False))
            if j + 1 < grid and i in rank:
                a, b = nodes[_lattice_id(i, j)], nodes[_lattice_id(i, j + 1)]
                arcs.append(Arc(b, a, bidirectional=False) if rank[i] % 2 == 0 else Arc(a, b, bidirectional=False))

    capacities: dict[str, int] = {}
    roots: set[str] = set()

    def spur(name: str, root: str, x: float, y: float, capacity: int = 1) -> str:
        """A node of its own at (x, y) on a two-way arc from the lattice node `root`."""
        nodes[name] = Node(name, x, y)
        arcs.append(Arc(nodes[root], nodes[name]))
        roots.add(root)
        if capacity > 1:
            capacities[name] = capacity
        return name

    # Warehouses: per side, k of them, each with two input and two output bays, every bay a spur node one spacing
    # outside the border.
    per_side = min(WAREHOUSES_PER_SIDE, grid // 12)
    sides = {
        "S": lambda t: ((t, 0), (sp * t, -sp)),
        "N": lambda t: ((t, grid - 1), (sp * t, sp * (grid - 1) + sp)),
        "W": lambda t: ((0, t), (-sp, sp * t)),
        "E": lambda t: ((grid - 1, t), (sp * (grid - 1) + sp, sp * t)),
    }
    warehouse_spec: list[tuple[str, list[str], list[str]]] = []
    for side, where in sides.items():
        for m in range(per_side):
            centre = round((m + 0.5) * grid / per_side)
            bays = []
            for offset in (-3, -1, 1, 3):
                t = min(max(centre + offset, 0), grid - 1)
                (bi, bj), (x, y) = where(t)
                bays.append(spur(f"bay_{side}{m}_{offset + 3}", _lattice_id(bi, bj), x, y))
            warehouse_spec.append((f"WH-{side}{m}", bays[:2], bays[2:]))

    def interior(fx: float, fy: float) -> tuple[int, int]:
        return round(fx * (grid - 1)), round(fy * (grid - 1))

    parking_spec = []
    for p, (fx, fy) in enumerate(_PARKING_AT):
        i, j = interior(fx, fy)
        name = spur(f"park_{p}", _lattice_id(i, j), sp * i + sp / 2, sp * j + sp / 2, capacity=_PARKING_CAPACITY)
        parking_spec.append((f"P{p}", name))
    charger_spec = []
    for c, (fx, fy) in enumerate(_CHARGERS_AT):
        i, j = interior(fx, fy)
        name = spur(f"chg_{c}", _lattice_id(i, j), sp * i + sp / 2, sp * j - sp / 2, capacity=_CHARGER_SLOTS)
        charger_spec.append((f"C{c}", name))

    graph = LayoutGraph(list(nodes.values()), arcs)
    layout = env.layout
    layout.set_network(Explicit(graph, capacities=capacities))
    node = layout.node

    traffic: TrafficController
    if controller == "reservation":
        traffic = ReservationController(env=env, graph=layout.graph())
    else:
        traffic = FreeFlowController()

    sku = SKU("pallet", weight=20.0, volume=0.5)
    warehouses = [
        Warehouse(
            env=env,
            name=name,
            input_bays=[node(b) for b in inputs],
            output_bays=[node(b) for b in outputs],
            n_slots=2,
            products=[sku],
            initial_inventory={sku: 10**7},
            pick_time=5.0,
            put_time=5.0,
        )
        for name, inputs, outputs in warehouse_spec
    ]
    parking = [ParkingArea(env=env, name=name, node=node(at), capacity=_PARKING_CAPACITY) for name, at in parking_spec]
    chargers = [ChargingStation(env=env, name=name, node=node(at), n_slots=_CHARGER_SLOTS) for name, at in charger_spec]

    kind = AGVType(
        name="agv",
        speed_profile=TrapezoidalProfile(
            max_speed=1.5, acceleration=0.5, deceleration=0.5, battery_degradation_fn=_full_speed
        ),
        battery_capacity=_BATTERY,
        weight_capacity=100.0,
        volume_capacity=2.0,
        recharge_fn=_fast_recharge,
        load_time=3.0,
        unload_time=3.0,
        length=1.2,
        min_gap=0.3,
    )
    start_rnd = random.Random(derive_seed(seed, "large-fleet.starts"))
    free_nodes = sorted(_lattice_id(i, j) for i in range(grid) for j in range(grid) if _lattice_id(i, j) not in roots)
    starts = start_rnd.sample(free_nodes, agvs)
    vehicles = [AGV(env=env, agv_type=kind, agv_id=f"V{a:03d}", initial_node=node(at)) for a, at in enumerate(starts)]
    for agv in vehicles:  # desynchronise the charges: start between 25 % and 100 %
        agv.battery.level = _BATTERY * start_rnd.uniform(0.25, 1.0)

    kwargs: dict[str, Any] = {}
    chosen = _make_router(router)
    if chosen is not None:
        kwargs["router"] = chosen
    fleet = FleetCoordinator(
        env=env,
        graph=layout.graph(),
        fleet=vehicles,
        warehouses=warehouses,
        charging_stations=chargers,
        parking_areas=parking,
        traffic_controller=traffic,
        name="fleet",
        **kwargs,
    )

    orders: list[TransferOrder] = []
    order_rnd = random.Random(derive_seed(seed, "large-fleet.orders"))
    per_second = rate * agvs / 3600.0

    def stream():
        while True:
            yield env.timeout(order_rnd.expovariate(per_second))
            origin, destination = order_rnd.sample(warehouses, 2)
            order = fleet.create_order(sku=sku, quantity=1, origin=origin, destination=destination)
            fleet.submit(order)
            orders.append(order)

    env.process(stream())
    return World(env, fleet, traffic, vehicles, warehouses, orders, nodes=len(nodes), arcs=len(arcs))


class Watch:
    """Counts what the run reports and no component keeps: the largest number of waits open at once, deadlocks
    left unresolved, and make-way moves. It subscribes to the bus and changes nothing."""

    def __init__(self, env: Environment) -> None:
        self.open_waits = 0
        self.max_open_waits = 0
        self.unresolved_reports = 0
        self.make_way_moves = 0
        env.bus.subscribe(self._started, (TrafficWaitStarted,))
        env.bus.subscribe(self._ended, (TrafficWaitEnded,))
        env.bus.subscribe(self._deadlock, (TrafficDeadlock,))
        env.bus.subscribe(self._routed, (AgvRouted,))

    def _started(self, event: TrafficWaitStarted) -> None:
        self.open_waits += 1
        self.max_open_waits = max(self.max_open_waits, self.open_waits)

    def _ended(self, event: TrafficWaitEnded) -> None:
        self.open_waits -= 1

    def _deadlock(self, event: TrafficDeadlock) -> None:
        if event.victim is None:
            self.unresolved_reports += 1

    def _routed(self, event: AgvRouted) -> None:
        if event.reason == "make_way":
            self.make_way_moves += 1


def events_processed(env: Environment) -> int:
    """SimPy events scheduled and no longer waiting so far: those processed, and those removed by `env.unschedule`.

    It is the ids handed out less the queue (the count is read from the repr of the id counter, which does not consume
    an id).
    """
    found = re.search(r"\d+", repr(env._eid))
    scheduled = int(found.group()) if found else 0
    return scheduled - len(env._queue)


def peak_memory_mb() -> float:
    """Peak resident memory of this process in MB, or 0 where the platform does not say."""
    try:
        import resource
    except ImportError:  # pragma: no cover - Windows
        return 0.0
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024 if sys.platform == "darwin" else 1024)  # bytes on macOS, kilobytes elsewhere


def standing_unresolved(traffic: TrafficController) -> int:
    """Deadlocked sets reported unresolved that still stand (the reservation controller keeps them)."""
    return len(getattr(traffic, "_unresolved", ()))


class OutOfBudget(Exception):
    pass


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grid", type=int, default=50, help="lattice side in nodes, even (default 50: 2,500 nodes)")
    parser.add_argument("--agvs", type=int, default=100)
    parser.add_argument("--rate", type=float, default=DEFAULT_RATE, help="orders per AGV per hour")
    parser.add_argument("--cross-every", type=int, default=1, help="a cross-aisle every N columns (1: every column)")
    parser.add_argument("--controller", choices=CONTROLLERS, default="reservation")
    parser.add_argument("--router", choices=ROUTERS, default="default")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--until", type=float, default=28800.0, help="simulated seconds (default 8 hours)")
    parser.add_argument("--slice", type=float, default=600.0, help="simulated seconds per slice")
    parser.add_argument("--budget", type=float, default=None, help="wall seconds before the run is cut short")
    parser.add_argument("--digest", action="store_true", help="enable the digest and print the fingerprint per slice")
    parser.add_argument("--profile", metavar="FILE", help="run under cProfile and write the stats to FILE")
    args = parser.parse_args(argv)

    print("args:", " ".join(argv if argv is not None else sys.argv[1:]))
    env = Environment(seed=args.seed, log_level="CRITICAL")
    if args.digest:
        env.enable_digest()
    t_build = time.perf_counter()
    world = build_world(
        env,
        grid=args.grid,
        agvs=args.agvs,
        rate=args.rate,
        cross_every=args.cross_every,
        controller=args.controller,
        router=args.router,
        seed=args.seed,
    )
    watch = Watch(env)
    env.activate()
    load = f"  load {os.getloadavg()[0]:.2f}" if hasattr(os, "getloadavg") else ""
    print(f"python {sys.version.split()[0]}{load}")
    built = time.perf_counter() - t_build
    print(f"world: {world.nodes} nodes, {world.arcs} arcs, {len(world.agvs)} AGVs; built in {built:.1f} s")

    fleet, orders = world.fleet, world.orders
    counts = fleet._traffic_counts

    def completed() -> int:
        return sum(order.status is OrderStatus.COMPLETED for order in orders)

    def stranded() -> int:
        return sum(agv.state is AGVState.STRANDED for agv in world.agvs)

    def fingerprint() -> str:
        return env.fingerprint().digest or "-"

    cut: str | None = None
    max_pending = 0
    profiler = cProfile.Profile() if args.profile else None
    alarm_ok = hasattr(signal, "SIGALRM") and args.budget is not None
    print(
        f"{'sim_s':>8} {'wall_s':>8} {'events':>10} {'subm':>6} {'done':>6} {'pend':>5} {'waits':>6} {'stuck':>5} "
        f"{'dlk':>4} {'mw':>5} {'maxopen':>7} {'strand':>6} {'util':>5} {'rss_mb':>7}"
    )
    t0 = time.perf_counter()

    def alarm(*_: object) -> None:
        raise OutOfBudget

    def alarm_cut() -> str:
        return f"alarm at the budget of {args.budget:.0f} s inside a slice, at simulated {env.now:.1f} s"

    # The alarm can fire at any bytecode after the timer is armed, so everything after arming is inside the outer
    # try, and the timer is cancelled by the first statement of the cleanup. The outer except covers an alarm that
    # fires after the inner handlers have been left; the handler is restored only once no alarm can come any more.
    previous = signal.signal(signal.SIGALRM, alarm) if alarm_ok else None
    try:
        try:
            if alarm_ok:
                signal.setitimer(signal.ITIMER_REAL, args.budget)
            if profiler:
                profiler.enable()
            reached = 0.0
            while reached < args.until:
                reached = min(reached + args.slice, args.until)
                env.run(until=reached)
                wall = time.perf_counter() - t0
                max_pending = max(max_pending, fleet.pending_count)
                print(
                    f"{env.now:8.0f} {wall:8.1f} {events_processed(env):10d} {len(orders):6d} {completed():6d} "
                    f"{fleet.pending_count:5d} {counts['waits']:6d} {counts['stuck_waits']:5d} "
                    f"{counts['deadlocks']:4d} {watch.make_way_moves:5d} {watch.max_open_waits:7d} "
                    f"{stranded():6d} {fleet.fleet_utilization:5.2f} "
                    f"{peak_memory_mb():7.0f}" + (f"  {fingerprint()}" if args.digest else ""),
                    flush=True,
                )
                if args.budget is not None and wall >= args.budget and reached < args.until:
                    cut = f"budget of {args.budget:.0f} s reached after the slice ending at {env.now:.0f} s"
                    break
        except OutOfBudget:
            cut = alarm_cut()
        except KeyboardInterrupt:
            cut = f"interrupted at simulated {env.now:.1f} s"
        finally:
            if alarm_ok:
                signal.setitimer(signal.ITIMER_REAL, 0)
    except OutOfBudget:
        cut = alarm_cut()
    finally:
        if alarm_ok:
            signal.signal(signal.SIGALRM, previous)
        if profiler:
            profiler.disable()
    wall = time.perf_counter() - t0
    if profiler:
        profiler.dump_stats(args.profile)

    done = completed()
    minutes = max(env.now, 1e-9) / 60.0
    print()
    print("== result")
    print(f"command: benchmarks/large_fleet.py {' '.join(argv if argv is not None else sys.argv[1:])}")
    print(f"completed: {'NO, CUT SHORT: ' + cut if cut else 'yes'}")
    print(f"simulated time reached: {env.now:.1f} s of {args.until:.0f} s")
    print(f"wall time: {wall:.2f} s ({wall / max(env.now, 1e-9):.4f} wall s per simulated s)")
    print(f"events processed: {events_processed(env)}")
    print(
        f"orders: submitted {len(orders)}, completed {done}, pending queue {fleet.pending_count}, "
        f"largest pending queue at the end of a slice {max_pending}"
    )
    print(
        f"traffic: waits {counts['waits']}, stuck waits {counts['stuck_waits']}, deadlocks {counts['deadlocks']} "
        f"({counts['deadlocks'] / minutes:.3f} per simulated minute), make-way moves {watch.make_way_moves}"
    )
    print(
        f"unresolved deadlocks: reported {watch.unresolved_reports}, standing at the end "
        f"{standing_unresolved(world.traffic)}; largest number of waits open at once {watch.max_open_waits}"
    )
    print(f"AGVs stranded: {stranded()}")
    print(f"fleet utilization: {fleet.fleet_utilization:.3f}")
    print(f"peak resident memory: {peak_memory_mb():.0f} MB")
    print(f"fingerprint: {fingerprint() if args.digest else 'digest not enabled (run with --digest)'}")
    return 1 if cut else 0


if __name__ == "__main__":
    sys.exit(main())
