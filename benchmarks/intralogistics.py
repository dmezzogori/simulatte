"""The advanced intralogistics example on buffers, scaled up (workload ``intralogistics-buffers-v1``). Report only.

The layout, SKUs, AGV type, parking, charging, slots and the example's own replenishment process are those of
``examples/intralogistics_advanced.py`` (16 nodes, 16 arcs, 5 SKUs): one transport request per pallet, an outbound order
of one to three pallets from bulk storage to dispatch, a replenishment order of a SKU's reorder quantity from receiving
into bulk storage when the SKU's pallets in bulk storage and on their way there fall below 10. So that the long horizon
keeps the stock flowing, receiving is a source buffer (it refills each position) and dispatch a sink buffer (it removes
each pallet); bulk storage holds 30 pallets of each SKU at the start, as in the example. The scale-up is in three
numbers: more AGVs (the example's five starting nodes are reused cyclically), a shorter outbound order interval and a
longer horizon; defaults are 20 AGVs, orders every 30 to 60 time units and 20 shifts of 28,800 time units. The run is
deterministic: the outbound orders draw from three named RNG streams of a fixed seed.

Modes, as in ``feeder.py`` (the coordinator and its fleet replace the shop floor); no collector is attached by default:

- ``none``: no collector and no domain-event subscriber.
- ``bare``: ``none`` with the default log sinks closed (diagnostic floor for the logging cost).
- ``kpi``: ``TraceRecorder(level="kpi")`` and a ``FleetKPIs`` collector.
- ``digest`` and ``full``: ``none`` plus ``env.enable_digest()`` or a ``TraceRecorder`` (default limits).

Usage::

    python benchmarks/intralogistics.py --mode none --warmup 1 --repeat 5 --processes 3 --json il-none.json

The JSON has the keys of ``run.py`` that ``compare.py`` and ``summarize.py`` read, with workload path
``intralogistics-buffers``.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import feeder
from run import _max_rss_mb, _version, provenance, quartiles
from simulatte.distributions import Uniform
from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    SKU,
    AGVType,
    Arc,
    Buffer,
    ChargingStation,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestParking,
    Node,
    ParkingArea,
    RoundRobin,
    ThresholdThenFull,
    TransportRequest,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

MODES = ("none", "bare", "kpi", "digest", "full")
SHIFT = 28800.0
SEED = 42
WORKLOAD = "intralogistics-buffers-v1"


class _Order:
    """An order: its SKU, kind, creation time, due date, transport requests and the pallets it was short of."""

    __slots__ = ("created_at", "due_date", "kind", "requests", "short", "sku")

    def __init__(self, sku: SKU, kind: str, created_at: float, due_date: float | None = None) -> None:
        self.sku, self.kind, self.created_at, self.due_date = sku, kind, created_at, due_date
        self.requests: list[TransportRequest] = []
        self.short = 0

    def open(self) -> bool:
        return any(r.mission is None or r.mission.concluded_at is None for r in self.requests)


def _layout() -> LayoutGraph:
    coordinates = {
        "RCV_IN": (0, 30),
        "RCV_OUT": (20, 30),
        "R1": (50, 30),
        "R2": (80, 30),
        "BULK_IN": (110, 30),
        "CHRG": (80, 15),
        "PARK": (100, 15),
        "BULK_OUT": (20, 0),
        "B1": (50, 0),
        "B2": (80, 0),
        "B3": (110, 0),
        "DSP_IN": (140, 0),
        "DSP_OUT": (160, 0),
        "B4": (80, -20),
        "B5": (100, -20),
        "B6": (110, -20),
    }
    nodes = {name: Node(id=name, x=x, y=y) for name, (x, y) in coordinates.items()}
    pairs = [
        ("RCV_IN", "RCV_OUT"),
        ("DSP_IN", "DSP_OUT"),
        ("RCV_OUT", "R1"),
        ("R1", "R2"),
        ("R2", "BULK_IN"),
        ("BULK_OUT", "B1"),
        ("B1", "B2"),
        ("B2", "B3"),
        ("B3", "DSP_IN"),
        ("R2", "B2"),
        ("R2", "CHRG"),
        ("CHRG", "PARK"),
    ]
    arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in pairs]
    arcs += [
        Arc(nodes[a], nodes[b], bidirectional=False)
        for a, b in (("B2", "B4"), ("B4", "B5"), ("B5", "B6"), ("B6", "B3"))
    ]
    return LayoutGraph(list(nodes.values()), arcs)


def _place(coordinator: Coordinator, order: _Order, quantity: int, sources: list[Buffer], to: Buffer) -> None:
    """Request `quantity` pallets of the order's SKU from the first of `sources` that has one, to `to`."""
    for _ in range(quantity):
        pallet = next((p for p in (b.available(order.sku) for b in sources) if p is not None), None)
        if pallet is None:
            order.short += 1
        else:
            order.requests.append(coordinator.request(pallet, to))


def _outbound(
    env: Any,
    coordinator: Coordinator,
    bulk: list[Buffer],
    dispatch: Buffer,
    skus: list[SKU],
    limits: tuple[float, float],
    interval: tuple[float, float],
    orders: list[_Order],
):
    rng = env.rng("outbound-orders")
    gap = env.bind(Uniform(*interval), kind="scalar", stream="outbound-orders/interval", owner="outbound-orders")
    due = env.bind(Uniform(1800, 3600), kind="scalar", stream="outbound-orders/due", owner="outbound-orders")
    while True:
        yield env.timeout(gap())
        sku = rng.choice(skus)
        max_qty = min(max(1, int(limits[0] // sku.weight)), max(1, int(limits[1] // sku.volume)))
        quantity = rng.randint(1, min(3, max_qty))
        order = _Order(sku, "outbound", env.now, env.now + due())
        _place(coordinator, order, quantity, bulk, dispatch)
        orders.append(order)


def _replenishment(
    env: Any,
    coordinator: Coordinator,
    receiving: Buffer,
    bulk: list[Buffer],
    quantities: dict[SKU, int],
    orders: list[_Order],
):
    open_orders: list[_Order] = []
    while True:
        yield env.timeout(60.0)
        open_orders = [order for order in open_orders if order.open()]
        for sku, quantity in quantities.items():
            on_hand = sum(len(buffer.pallets(sku)) for buffer in bulk)
            incoming = sum(
                1
                for order in open_orders
                if order.sku == sku
                for r in order.requests
                if r.mission is None or r.mission.concluded_at is None
            )
            if on_hand + incoming < 10:
                order = _Order(sku, "replenishment", env.now)
                _place(coordinator, order, quantity, [receiving], bulk[-1])
                orders.append(order)
                open_orders.append(order)


def run(args: argparse.Namespace, *, mode: str, trace_path: Path | None) -> dict[str, Any]:
    """Build the scaled-up advanced example, run it to the horizon and close the environment, timing all of it."""
    gc.collect()
    horizon = args.shifts * SHIFT
    start = time.perf_counter()
    env = Environment(seed=SEED)
    if mode == "digest":
        env.enable_digest()
    elif mode in ("full", "kpi"):
        from simulatte.trace import TraceRecorder

        assert trace_path is not None
        TraceRecorder(env, trace_path, level="kpi" if mode == "kpi" else "full")
    elif mode == "bare":
        for sink in env.sinks:
            sink.close()
    env.layout.set_network(Explicit(_layout()))
    at = env.layout.node

    skus = [
        SKU(id="Pallet-A-Heavy", weight=120.0, volume=0.5),
        SKU(id="Pallet-B-Medium", weight=50.0, volume=0.8),
        SKU(id="Pallet-C-Light", weight=10.0, volume=0.3),
        SKU(id="Pallet-D-Bulky", weight=30.0, volume=1.2),
        SKU(id="Pallet-E-Small", weight=5.0, volume=0.1),
    ]
    receiving = Buffer(env=env, name="Receiving", node=at("RCV_OUT"), capacity=200, source=skus, pick_time=23.0)
    bulk = [
        Buffer(
            env=env,
            name="Bulk Storage",
            node=at("BULK_OUT"),
            capacity=150,
            initial={sku: 30 for sku in skus},
            pick_time=29.0,
            put_time=18.0,
        ),
        Buffer(env=env, name="Bulk Storage In", node=at("BULK_IN"), capacity=150, pick_time=29.0, put_time=18.0),
    ]
    dispatch = Buffer(env=env, name="Dispatch", node=at("DSP_IN"), capacity=200, sink=True, put_time=12.0)
    agv_type = AGVType(
        name="heavy-duty",
        speed_profile=TrapezoidalProfile(
            max_speed=2.0,
            acceleration=0.8,
            deceleration=1.0,
            battery_degradation_fn=lambda level: 1.0 if level >= 0.3 else 0.7 + level,
            load_speed_factor_fn=lambda weight: max(0.5, 1.0 - weight / 300),
        ),
        battery_capacity=100.0,
        depletion_fn=lambda distance, load_weight, speed: distance * 0.02 * (1.0 + load_weight / 200),
        load_time=12.0,
        unload_time=10.0,
    )
    starting = [at(n) for n in ("PARK", "BULK_OUT", "B1", "R1", "B3")]
    agvs = [
        AGV(env=env, agv_type=agv_type, agv_id=f"AGV-{i + 1}", initial_node=starting[i % len(starting)])
        for i in range(args.agvs)
    ]
    fleet = Fleet(
        env=env,
        graph=env.layout.graph(),
        vehicles=agvs,
        charging_stations=[ChargingStation(env=env, name="Charger", node=at("CHRG"), n_slots=2)],
        parking_areas=[ParkingArea(env=env, name="Parking", node=at("PARK"), capacity=3)],
    )
    coordinator = Coordinator(
        env=env,
        fleets=[fleet],
        controller=Controller(charging=ThresholdThenFull(threshold=0.2), dispatch=RoundRobin(), rest=NearestParking()),
    )
    if mode == "kpi":
        from simulatte.intralogistics import FleetKPIs

        FleetKPIs(fleet).attach(env)
    orders: list[_Order] = []
    interval = (args.interval_min, args.interval_max)
    # an order's quantity is bounded by the weight and volume a vehicle of 0.18.0 carried (150 kg, 1.5 m3)
    env.process(_outbound(env, coordinator, bulk, dispatch, skus, (150.0, 1.5), interval, orders))
    quantities = dict(zip(skus, (1, 1, 5, 1, 10), strict=True))
    env.process(_replenishment(env, coordinator, receiving, bulk, quantities, orders))
    feeder._check_logging(env, active=mode != "bare")
    if mode in ("none", "bare") and feeder._domain_subscribers(env.bus):
        raise RuntimeError(f"mode {mode!r} must run without domain-event subscribers")
    env.run(until=horizon)
    env.close()
    wall = time.perf_counter() - start

    trajectory = hashlib.sha256()
    inputs = hashlib.sha256()
    by_status = {"completed": 0, "open": 0, "short": 0}
    for index, o in enumerate(orders):
        request = (index, o.kind, o.sku.id, len(o.requests) + o.short, float(o.created_at), o.due_date)
        inputs.update((json.dumps(request) + "\n").encode())
        status = "short" if o.short else "open" if o.open() else "completed"
        by_status[status] += 1
        missions = [
            None
            if r.mission is None
            else (
                r.pallet.id,
                r.mission.agv.id,
                r.mission.confirmed_at,
                r.mission.picked_up_at,
                r.mission.concluded_at,
            )
            for r in o.requests
        ]
        trajectory.update((json.dumps([*request, status, missions]) + "\n").encode())
    digest = env.fingerprint().digest if mode in ("digest", "full", "kpi") else None
    return {
        "wall_s": wall,
        "counts": {
            "orders": len(orders),
            "by_status": {k: v for k, v in by_status.items() if v},
            "inputs": inputs.hexdigest(),
            "trajectory": trajectory.hexdigest(),
        },
        "digest": digest,
    }


def _in_process(args: argparse.Namespace) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        trace_path = Path(tmp) / "il.simtrace"
        samples, results = [], []
        for i in range(args.warmup + args.repeat):
            trace_path.unlink(missing_ok=True)
            result = run(args, mode=args.mode, trace_path=trace_path)
            if i >= args.warmup:
                samples.append(result["wall_s"])
                results.append(result)
            print(f"{'warmup' if i < args.warmup else 'run'} {i + 1}: {result['wall_s']:.4f} s", file=sys.stderr)
        if len({(json.dumps(r["counts"], sort_keys=True), r["digest"]) for r in results}) != 1:
            raise RuntimeError("repeated runs gave different digests or trajectories")
        trace_bytes = os.path.getsize(trace_path) if args.mode in ("kpi", "full") else None
    q1, median, q3 = quartiles(samples)
    interval = f"{args.interval_min}-{args.interval_max}"
    spec = f"{WORKLOAD} agvs={args.agvs} shifts={args.shifts} interval={interval}"
    return {
        "label": args.label or feeder.default_label(),
        "simulatte_version": _version(),
        "has_trace": feeder.has_trace(),
        "mode": args.mode,
        "python": {
            "implementation": sys.implementation.name,
            "version": platform.python_version(),
            "build": platform.python_build()[0],
        },
        "platform": {"system": platform.system(), "machine": platform.machine(), "node": platform.node()},
        **provenance(),
        "workload": {
            "path": "intralogistics-buffers",
            "sha256": hashlib.sha256(spec.encode()).hexdigest(),
            "params": {
                "agvs": args.agvs,
                "shifts": args.shifts,
                "interval": [args.interval_min, args.interval_max],
                "seed": SEED,
            },
            "horizon": args.shifts * SHIFT,
        },
        "counts": results[-1]["counts"],
        "subscribers": None,
        "digest": results[-1]["digest"],
        "warmup": args.warmup,
        "repeat": args.repeat,
        "processes": 1,
        "process_medians_s": [median],
        "samples_s": samples,
        "median_s": median,
        "iqr_s": q3 - q1,
        "min_s": min(samples),
        "max_s": max(samples),
        "peak_mb": None,
        "rss_before_mb": None,
        "trace_bytes": trace_bytes,
    }


def _flags(args: argparse.Namespace) -> list[str]:
    return [
        *("--mode", args.mode),
        *("--agvs", str(args.agvs)),
        *("--shifts", str(args.shifts)),
        *("--interval-min", str(args.interval_min)),
        *("--interval-max", str(args.interval_max)),
    ]


def _multi_process(args: argparse.Namespace) -> dict[str, Any]:
    outs = []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(args.processes):
            path = Path(tmp) / f"child{i}.json"
            command = [sys.executable, __file__, *_flags(args), "--warmup", str(args.warmup)]
            command += ["--repeat", str(args.repeat), "--processes", "1", "--no-memory", "--json", str(path)]
            if args.label:
                command += ["--label", args.label]
            subprocess.run(command, check=True)
            outs.append(json.loads(path.read_text()))
    if len({(json.dumps(o["counts"], sort_keys=True), o["digest"]) for o in outs}) != 1:
        raise RuntimeError("processes gave different digests or trajectories")
    out = outs[0]
    samples = [s for o in outs for s in o["samples_s"]]
    q1, median, q3 = quartiles(samples)
    out.update(
        processes=args.processes,
        process_medians_s=[o["median_s"] for o in outs],
        samples_s=samples,
        median_s=median,
        iqr_s=q3 - q1,
        min_s=min(samples),
        max_s=max(samples),
    )
    return out


def memory_probe(args: argparse.Namespace) -> dict[str, float]:
    before = _max_rss_mb()
    with tempfile.TemporaryDirectory() as tmp:
        run(args, mode=args.mode, trace_path=Path(tmp) / "probe.simtrace")
    return {"rss_before_mb": before, "peak_mb": _max_rss_mb()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=MODES, default="none")
    parser.add_argument("--agvs", type=int, default=20)
    parser.add_argument("--shifts", type=float, default=20, help="horizon in shifts of 28,800 time units")
    parser.add_argument("--interval-min", type=float, default=30.0, help="outbound order interval, lower bound")
    parser.add_argument("--interval-max", type=float, default=60.0, help="outbound order interval, upper bound")
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--repeat", type=int, default=5, help="timed runs (per process)")
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--json", help="write the results here (default: stdout)")
    parser.add_argument("--label", help="name of the measured version in reports")
    parser.add_argument("--memory", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--memory-probe", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.agvs < 1 or args.shifts <= 0 or not 0 < args.interval_min <= args.interval_max:
        parser.error("use positive AGV count, horizon and ordered positive interval bounds")
    if args.repeat < 1 or args.warmup < 0 or args.processes < 1:
        parser.error("repeat/processes must be positive and warmup must be nonnegative")
    if args.memory_probe:
        json.dump(memory_probe(args), sys.stdout)
        return 0
    out = _in_process(args) if args.processes == 1 else _multi_process(args)
    if args.memory:
        completed = subprocess.run(
            [sys.executable, __file__, *_flags(args), "--memory-probe"], capture_output=True, text=True, check=True
        )
        out.update(json.loads(completed.stdout))
    text = json.dumps(out, indent=2)
    if args.json:
        Path(args.json).write_text(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
