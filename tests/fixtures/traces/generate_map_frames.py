"""Frame fixtures for the Studio map: ``python tests/fixtures/traces/generate_map_frames.py [--out DIR]``.

Each fixture is one JSON file ``{time, cursor, state, initialState, layout}``, the parts of a ``PreparedFrame`` that
come from a recording. The TypeScript tests (``studio/packages/scene/test/fixtures.ts``) and the render harness
(``studio/harness``) load them, so the map is developed and looked at without a simulation run.

The intralogistics examples (``examples/``) are recorded as ``generate.record_example`` records them (the corridor with
seed 19, the advanced one with its own seed 42 and ``main(plot=False)``, the simple and the intermediate one with seed
0, the model with a stand, a rack, a staging area and a dock with seed 19, and the plant warehouse,
``examples/plant_warehouse.py``, with seed 19, the seed of the ``example_plant`` trace fixture). The state is the
trace's ``state_at`` and the layout is the trace's bundle, cut down to what the scene reads: ``schema_version``,
``resolved``, ``network.graph``, ``bindings`` and ``targets``. Every other key of the bundle (hashes, layers, leaves,
dependencies, auto, aliases, algorithms, stages, topology, diagnostics, required_paths, the other ``network`` keys) is
dropped.

Everything the map reads (the vehicle size, the facilities' ``node_ids`` and positions, ``wait``, ``route``,
the capacities, the fleet counters, a buffer's ``pallets`` and a vehicle's ``pallet`` and ``mission``) is recorded;
nothing is added by hand except in ``two-fleets`` (a second fleet), ``sprites`` and ``warehouse-sprites``, which are
built by hand. The generator fails when an example no longer gives the measured facts the tests rely on
(:func:`check_corridor`, :func:`check_advanced`, :func:`check_moving`, :func:`check_components`, :func:`check_plant`,
:func:`check_yard`, :func:`check_passing`).
``plant`` is the plant at the first whole second at which its line is not free, a truck at its dock holds at least two
pallets with a vehicle inside it, the rack at least four and both staging areas hold pallets (:func:`plant_frame`).
``plant-yard`` is the small reference plant (``sr01_config()``) with the test controller and three fixed orders,
the scenario of ``tests/intralogistics/plant/test_recorded_state.py`` (seed 9950200) with order 1 larger and later
and order 3 later
(:func:`record_yard`), at the first whole second at which two trucks wait in the yard, a truck is at the dock, an open
order is past its deadline, one order's area is freed and each staging area holds an order (:func:`yard_frame`,
2480 s).
``plant-passing`` is the transverse reference plant (``sr03a_config()``) with the test controller and an order every
300 s (``SR03A_ROWS``; :func:`record_passing`), at the first whole second at
which two vehicles move in opposite directions on one arc of a backbone, which is two-lane (:func:`passing_filled`,
:func:`passing_frame`): the map draws them side by side.
``bare-layout`` stands for a trace of an older version, which records none of these: the corridor example is
recorded for it once more with the facilities' ``node_ids`` withheld (:func:`without_node_ids`, which leaves them
in the grid), and the vehicle size,
``wait``, ``route``, capacities and counters it records are deleted from it (:func:`unsized`, :func:`unrouted`,
:func:`uncounted`).

A recording of 0.18.0, with ``warehouse`` and ``order`` entities, is not written here: its frame is frozen in
``studio/fixtures/frozen/corridor-wait-0.18.0.json`` (made once with simulatte 0.18.0, never regenerated).
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import runpy
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate

from simulatte import Trace, TraceRecorder
from simulatte.environment import Environment
from simulatte.layout.auto import outline_box
from simulatte.layout.layout import Layout
from simulatte.layout.types import Point
from simulatte.trace import ChunkLimits

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "studio" / "fixtures" / "map"
LARGE_SEQ = 10**9
"""A sequence number above every event: ``state_at((t, LARGE_SEQ))`` is the state after everything at time `t`."""

Plain = dict[str, Any]


# ---------------------------------------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------------------------------------


def record_main(path: Path, example: str, *, seed: int, **kwargs: Any) -> None:
    """Run ``main(**kwargs)`` of ``examples/<example>.py`` with its environment recording to `path`.

    As ``generate.record_example``, which cannot pass arguments to ``main``: the script's ``Environment`` is replaced,
    in its namespace only, by a subclass that fixes the seed and the provenance and attaches the recorder.
    """
    limits = ChunkLimits(max_events=200, max_bytes=1 << 30, max_latency_s=3600.0)

    class Recorded(Environment):
        def __init__(self, **_: Any) -> None:  # the script's own seed is replaced by `seed`
            super().__init__(seed=seed, provenance=generate.PROVENANCE)
            TraceRecorder(self, path, chunk_limits=limits)

    main = runpy.run_path(str(generate.EXAMPLES / f"{example}.py"), run_name="__headless__")["main"]
    main.__globals__["Environment"] = Recorded
    with generate.fixed_volatile_metadata(), redirect_stdout(io.StringIO()):
        main(**kwargs)


# ---------------------------------------------------------------------------------------------------------
# What a frame holds
# ---------------------------------------------------------------------------------------------------------


def reduce_layout(bundle: Plain | None) -> Plain | None:
    """The layout of a fixture: only what the scene reads (see the module docstring)."""
    if bundle is None:
        return None
    network = bundle["network"]
    return {
        "bindings": bundle["bindings"],
        "network": None if network is None else {"graph": network["graph"]},
        "resolved": bundle["resolved"],
        "schema_version": bundle["schema_version"],
        "targets": bundle["targets"],
    }


class Recording:
    """An opened trace with its events read once, as plain data."""

    def __init__(self, path: Path) -> None:
        self.trace = Trace.open(path)
        assert self.trace.cursor_range is not None
        self.events = [(e.t, e.seq, e.type, generate.plain(e.payload)) for e in self.trace.events()]
        self.layout = reduce_layout(generate.plain(self.trace.layout.to_dict()) if self.trace.layout else None)

    def state(self, cursor: tuple[float, int]) -> Plain:
        return generate.plain(self.trace.state_at(cursor))

    def cursor_at(self, t: float) -> tuple[float, int]:
        """The cursor of the last event at or before time `t`, or the activation cursor."""
        assert self.trace.cursor_range is not None
        found = self.trace.cursor_range[0]
        for time, seq, _type, _payload in self.events:
            if time > t:
                break
            found = (time, seq)
        return found


# ---------------------------------------------------------------------------------------------------------
# A trace of an older version, for ``bare-layout``
# ---------------------------------------------------------------------------------------------------------


def unsized(layout: Plain) -> Plain:
    """`layout` as a trace recorded before the vehicle size: no ``size`` in the targets, vehicles 1 x 1 m.

    ``bare-layout`` stands for such a trace; the corridor example records its vehicles' size."""
    layout = json.loads(json.dumps(layout))
    for name, target in layout["targets"].items():
        if target.pop("size", None) is not None:
            layout["resolved"]["placements"][name]["footprint"].update(width=1.0, depth=1.0)
    return layout


def unrouted(frame: Plain) -> Plain:
    """`frame` as a trace of an older version: no vehicle has a ``wait`` or a ``route`` field."""
    for state in (frame["state"], frame["initialState"]):
        for fields in state.values():
            if fields["$kind"] == "agv":
                del fields["wait"], fields["route"]
    return frame


RECORDED_SINCE_TASK_14 = {
    "agv": ("battery_capacity",),
    "parking_area": ("capacity",),
    "charging_station": ("slots",),
    "fleet": ("waits", "stuck_waits", "deadlocks"),
}
"""The capacities and the fleet counters, by entity kind."""


def uncounted(frame: Plain) -> Plain:
    """`frame` as a trace of an older version: no capacity and no fleet counter."""
    for state in (frame["state"], frame["initialState"]):
        for fields in state.values():
            for name in RECORDED_SINCE_TASK_14.get(fields["$kind"], ()):
                del fields[name]
    return frame


@contextmanager
def without_node_ids() -> Iterator[None]:
    """Record as an older version did: no facility target carries ``node_ids``, so the placement packs them in the
    grid."""
    bound_nodes = Layout._bound_nodes
    Layout._bound_nodes = lambda self, refs: None
    try:
        yield
    finally:
        Layout._bound_nodes = bound_nodes


def frame_of(recording: Recording, t: float) -> Plain:
    """The fixture of `recording` at time `t`: the state after every event at `t`."""
    cursor = recording.cursor_at(t)
    bounds = recording.trace.cursor_range
    assert bounds is not None
    return {
        "cursor": [cursor[0], cursor[1]],
        "initialState": recording.state(bounds[0]),
        "layout": recording.layout,
        "state": recording.state((t, LARGE_SEQ)),
        "time": t,
    }


# ---------------------------------------------------------------------------------------------------------
# Measured facts: the generator fails when the examples no longer give them
# ---------------------------------------------------------------------------------------------------------


def _strips(layout: Plain) -> dict[frozenset[str], set[tuple[str, str]]]:
    strips: dict[frozenset[str], set[tuple[str, str]]] = {}
    for arc in layout["network"]["graph"]["arcs"]:
        strips.setdefault(frozenset((arc["source"], arc["target"])), set()).add((arc["source"], arc["target"]))
    return strips


def check_corridor(frame: Plain) -> None:
    state, layout = frame["state"], frame["layout"]
    graph = layout["network"]["graph"]
    assert (len(graph["nodes"]), len(graph["arcs"])) == (13, 22), "corridor graph"
    assert not any(arc.get("passing") for arc in graph["arcs"]), "no arc has passing"
    strips = _strips(layout)
    assert len(strips) == 15, "15 strips"
    one_way = {tuple(sorted(s)) for s, arcs in strips.items() if len(arcs) == 1}
    assert one_way == {
        ("J1", "W_N"), ("W", "W_N"), ("W", "W_S"), ("J1", "W_S"),
        ("E_S", "J2"), ("E", "E_S"), ("E", "E_N"), ("E_N", "J2"),
    }, one_way  # fmt: skip
    a1, a2, a3 = state["AGV-1"], state["AGV-2"], state["AGV-3"]
    assert (a1["node"], a1["state"], a1["motion"], a1["pallet"]) == ("C", "TRAFFIC_WAIT", None, "pallet-0")
    mission = {"id": "mission-0", "pallet": "pallet-0", "origin": "West/0", "destination": "East-In/0"}
    assert a1["mission"] == {**mission, "state": "loaded_travel"}, a1["mission"]
    assert a1["heading"] == 0.0
    motion = a2["motion"]
    assert (motion["from"], motion["to"], a2["state"], a2["pallet"]) == ("M2", "D", "LOADED_TRAVEL", "pallet-50")
    assert (a2["mission"]["origin"], a2["mission"]["destination"]) == ("East/0", "West-In/0"), a2["mission"]
    assert math.isclose(a2["heading"], math.pi)
    # position along the piecewise description: 8.5 s at 1.5 m/s, then a deceleration of 0.5 m/s2
    elapsed = frame["time"] - motion["t_start"]
    run = 1.5 * elapsed if elapsed <= 8.5 else 12.75 + 1.5 * (elapsed - 8.5) - 0.25 * (elapsed - 8.5) ** 2
    assert math.isclose(70.0 - run, 57.53, abs_tol=0.01), "AGV-2 at x = 57.53"
    assert (a3["node"], a3["state"], a3["motion"], a3["pallet"]) == ("W", "SERVICE", None, None)
    assert (a3["mission"]["origin"], a3["mission"]["state"]) == ("West/1", "picking_up"), a3["mission"]
    assert math.isclose(a3["heading"], -2.356, abs_tol=1e-3)
    # held: reserved by a vehicle itself, or a member of a zone that is
    members = {m for v in state.values() if v["$kind"] == "zone" and v["reserved_by"] for m in v["members"]}
    held = {k for k, v in state.items() if v["$kind"] == "segment" and (v["forward"] or v["backward"])} | {
        k for k, v in state.items() if v["$kind"] == "node" and v["reserved_by"]
    }
    held |= members
    held_strips = {k for k in held if state[k]["$kind"] == "segment"}
    assert held_strips == {"C~M1", "J1~M1", "D~M2", "J2~M2", "W~W_N"}, held_strips
    held_nodes = {k for k in held if state[k]["$kind"] == "node"}
    assert held_nodes == {"C", "D", "W", "M1", "M2"}, held_nodes
    assert not state["C~D"]["forward"] and not state["C~D"]["backward"]
    # the sources keep every position filled; the sinks hold nothing yet and have the drop-offs reserved
    assert (len(state["East"]["pallets"]), len(state["West"]["pallets"]), state["West"]["capacity"]) == (50, 50, 50)
    assert (state["West-In"]["pallets"], state["East-In"]["pallets"]) == ({}, {})
    assert state["East-In"]["reserved"] == {"East-In/0": "mission-0", "East-In/1": "mission-2"}, state["East-In"]
    assert state["coordinator-0"]["requests"] == ["request-3", "request-4"], state["coordinator-0"]
    assert not any(v["$kind"] in {"warehouse", "order"} for v in state.values()), "the fleet layer only"
    assert state["Siding"]["parked"] == []
    wait = a1["wait"]
    assert math.isclose(wait["since"], 121.5426, abs_tol=1e-4) and wait["node"] == "D", wait
    assert wait["resources"] == ["corridor:M2", "C~D", "D"] and wait["blockers"] == ["AGV-2"], wait
    assert a1["route"]["nodes"] == ["W", "W_S", "J1", "M1", "C", "D", "M2", "J2", "E_S", "E"]
    assert a2["wait"] is None and a3["wait"] is None
    assert a3["route"] is None, "AGV-3 arrived"
    fleet = state["tuggers"]
    assert (fleet["waits"], fleet["deadlocks"], fleet["stuck_waits"]) == (2, 0, 0), fleet
    assert state["Siding"]["capacity"] == 3
    # the type has length 1.2 and no width: size [1.2, 0.6] and the footprint 1.2 x 0.6
    for name in ("AGV-1", "AGV-2", "AGV-3"):
        footprint = layout["resolved"]["placements"][name]["footprint"]
        assert layout["targets"][name]["size"] == [1.2, 0.6], name
        assert (footprint["width"], footprint["depth"]) == (1.2, 0.6), name


def check_moving(frame: Plain, expected: dict[str, tuple[str, str, str]]) -> None:
    """Every vehicle of `frame` carries a pallet and moves: its recorded state and the arc under way are `expected`."""
    agvs = {k: v for k, v in frame["state"].items() if v["$kind"] == "agv"}
    found = {k: (v["state"], v["motion"]["from"], v["motion"]["to"]) for k, v in agvs.items() if v["motion"]}
    assert found == expected, found
    assert all(v["pallet"] and v["mission"]["state"] == "loaded_travel" for v in agvs.values()), "every one loaded"


def check_advanced(frame: Plain) -> None:
    state = frame["state"]
    assert not any(v["$kind"] in {"segment", "zone"} for v in state.values()), "no ReservationController"
    layout = frame["layout"]
    for name, placement in layout["resolved"]["placements"].items():
        if layout["targets"][name]["kind"] == "agv":
            assert placement["footprint"]["width"] == placement["footprint"]["depth"] == 1.0, "vehicles stay 1 x 1"
            assert "size" not in layout["targets"][name]
    agv3 = state["AGV-3"]
    assert (agv3["state"], agv3["node"]) == ("CHARGING", "CHRG"), agv3
    assert state["Charger"]["slots_in_use"] == 1
    assert state["Parking"]["parked"] == ["AGV-5", "AGV-2", "AGV-4"], state["Parking"]


def check_components(frame: Plain) -> None:
    """At 1340 s the second truck holds 4 pallets with C-1 inside it, the rack 23 (in at least two of its verticals) and
    the staging area 1, and every fleet has a vehicle at work."""
    state = frame["state"]
    kinds = {fields["$kind"] for fields in state.values()}
    assert {"stand", "rack", "staging_area", "dock", "truck"} <= kinds, kinds
    assert state["Dock"]["truck"] == "truck-1", state["Dock"]
    truck = state["truck-1"]
    assert (len(truck["pallets"]), truck["inside"]) == (4, "C-1"), truck
    assert (len(state["Rack"]["pallets"]), len(state["Staging"]["pallets"])) == (23, 1)
    rack = state["Rack"]
    per_vertical = len(rack["sides"]) * len(rack["levels"])  # slot index = (vertical * sides + side) * levels + level
    held = {int(position.rsplit("/", 1)[1]) // per_vertical for position in rack["pallets"]}
    assert len(held) >= 2, held  # the fill of a vertical is told apart from the rack's only when two verticals hold one
    working = {fields["fleet"] for fields in state.values() if fields["$kind"] == "agv" and fields["state"] != "IDLE"}
    assert working == {"A", "B", "C"}, working


PLANT_KINDS = {"production_line", "stand", "rack", "staging_area", "dock", "truck", "parking_area", "charging_station"}
"""The kinds of the plant that the map draws as facilities, a truck as the shape of its dock."""


def plant_filled(state: Plain) -> bool:
    """The line is not free, a truck at the dock holds at least two pallets with a vehicle inside it, the rack holds at
    least four pallets and both staging areas hold pallets."""
    truck = state.get(state["dock-D0"]["truck"] or "")
    return (
        state["line-L1"]["state"] != "free"
        and truck is not None
        and len(truck["pallets"]) >= 2
        and truck["inside"] is not None
        and len(state["rack-W0"]["pallets"]) >= 4
        and all(state[area]["pallets"] for area in ("area-0.0", "area-0.1"))
    )


def plant_frame(recording: Recording) -> Plain:
    """The frame of the plant at the first whole second at which :func:`plant_filled` holds."""
    bounds = recording.trace.cursor_range
    assert bounds is not None
    for second in range(math.floor(bounds[1][0]) + 1):
        if plant_filled(recording.state((float(second), LARGE_SEQ))):
            return frame_of(recording, float(second))
    raise SystemExit("no whole second of the plant's run has the line busy, a truck loading and the holders filled")


def check_plant(frame: Plain) -> None:
    """At 1912 s the line awaits pick-up, the first truck holds 2 pallets with C-1 inside it, the rack 4 of 24 and the
    staging areas 3 and 6 of 33; every kind of the plant is in the state; the plant's coordinator records three
    open orders, order 1 at its dock with 6 staged and 2 loaded, and an empty yard."""
    state = frame["state"]
    assert frame["time"] == 1912.0, frame["time"]
    kinds = {fields["$kind"] for fields in state.values()}
    assert kinds >= PLANT_KINDS, kinds
    line = state["line-L1"]
    assert (line["state"], line["stand"]) == ("awaiting_pickup", "stand-L1"), line
    assert state["dock-D0"]["truck"] == "truck-order-1", state["dock-D0"]
    truck = state["truck-order-1"]
    assert (len(truck["pallets"]), truck["inside"]) == (2, "C-1"), truck
    rack = state["rack-W0"]
    assert (len(rack["pallets"]), rack["capacity"]) == (4, 24), rack
    areas = [state[area] for area in ("area-0.0", "area-0.1")]
    assert [(len(area["pallets"]), area["capacity"]) for area in areas] == [(3, 33), (6, 33)], areas
    vehicles = sorted(k for k, fields in state.items() if fields["$kind"] == "agv")
    assert vehicles == ["A-1", "B-1", "C-1"], vehicles
    coordinator = state["coordinator"]
    assert (coordinator["$kind"], coordinator["yard"], coordinator["completed"]) == ("plant_coordinator", [], 0)
    orders = coordinator["orders"]
    assert {order: record["state"] for order, record in orders.items()} == {
        "order-1": "at_dock",
        "order-2": "assigned",
        "order-3": "released",
    }, orders
    first = orders["order-1"]
    assert (first["staged"], first["loaded"], first["truck"]) == (6, 2, "truck-order-1"), first


YARD_SEED = 9950200
"""The seed of ``tests/intralogistics/plant/test_recorded_state.py``."""
YARD_HORIZON = 2700.0
"""Every order of :func:`record_yard` is completed before it (the last at about 2650 s)."""


def record_yard(path: Path) -> None:
    """The small reference plant with the test controller (``ReleaseFirstFree``) and three fixed orders of its times,
    recorded to `path` until :data:`YARD_HORIZON`: order 1 (5 pallets of S1, appointment 1800, deadline 2400) whose
    truck arrives at 2300; order 2 (1 pallet of S1, deadline 2401) whose truck arrives at 1401 and waits in the yard
    until order 1's truck has left; order 3 (2 pallets of S2, appointment 2400, deadline 3000) whose truck arrives at
    1500 and waits behind order 2's."""
    sys.path.insert(0, str(ROOT))
    from tests.intralogistics.plant.support import checked_run, plant_with, sr01_config, timed_order

    rows = [
        timed_order(1, 600.0, (("S1", 5),), arrival=2300.0),
        timed_order(2, 601.0, (("S1", 1),), arrival=1401.0),
        timed_order(3, 1200.0, (("S2", 2),), arrival=1500.0),
    ]
    plant = plant_with(sr01_config().replace("run.seed", YARD_SEED), rows)
    TraceRecorder(plant.env, path, chunk_limits=ChunkLimits(max_events=200, max_bytes=1 << 30, max_latency_s=3600.0))
    with generate.fixed_volatile_metadata():
        checked_run(plant, steps=200_000, until=YARD_HORIZON)()
        plant.env.close()
    assert plant.env.failure is None, plant.env.failure


def yard_filled(state: Plain, t: float) -> bool:
    """Two trucks wait in the yard, a truck is at the dock, an open order is past its deadline at `t`, an open order's
    area is freed and each staging area holds an open order (assigned to it, its area not freed)."""
    coordinator = state["coordinator"]
    orders = coordinator["orders"].values()
    held = {order["area"] for order in orders if order["area"] is not None and not order["area_freed"]}
    return (
        len(coordinator["yard"]) == 2
        and state["dock-D0"]["truck"] is not None
        and any(order["deadline"] < t for order in orders)
        and any(order["area_freed"] for order in orders)
        and held == {"area-0.0", "area-0.1"}
    )


def yard_frame(recording: Recording) -> Plain:
    """The frame of :func:`record_yard` at the first whole second at which :func:`yard_filled` holds."""
    for second in range(math.floor(YARD_HORIZON) + 1):
        if yard_filled(recording.state((float(second), LARGE_SEQ)), float(second)):
            return frame_of(recording, float(second))
    raise SystemExit("no whole second of the yard's run has two trucks waiting, one at the dock and a late order")


def check_yard(frame: Plain) -> None:
    """At 2480 s orders 2 and 3 wait in the yard since 1401 and 1500, order 1's truck is at the dock with 4 of its 5
    pallets loaded, orders 1 and 2 are past their deadlines and order 3 is not, order 1's area is freed and holds order
    3, and no order is completed."""
    state = frame["state"]
    assert frame["time"] == 2480.0, frame["time"]
    coordinator = state["coordinator"]
    assert coordinator["$kind"] == "plant_coordinator", coordinator
    assert coordinator["yard"] == [{"order": "order-2", "arrival": 1401.0}, {"order": "order-3", "arrival": 1500.0}]
    assert (coordinator["completed"], coordinator["completed_late"]) == (0, 0), coordinator
    orders = coordinator["orders"]
    keys = ("state", "area", "dock", "area_freed", "staged", "loaded", "quantity", "deadline")
    shown = {order: tuple(record[key] for key in keys) for order, record in orders.items()}
    assert shown == {
        "order-1": ("at_dock", "area-0.0", "dock-D0", True, 5, 4, 5, 2400.0),
        "order-2": ("in_yard", "area-0.1", "dock-D0", False, 1, 0, 1, 2401.0),
        "order-3": ("in_yard", "area-0.0", "dock-D0", False, 0, 0, 2, 3000.0),
    }, shown
    assert (state["dock-D0"]["truck"], orders["order-1"]["truck"]) == ("truck-order-1", "truck-order-1")


PASSING_HORIZON = 3600.0
"""The horizon of the run of the transverse plant: its ten orders are issued from 300 to 3000 s."""
BACKBONE_NODE = re.compile(r"[ABC]:\d+")
"""The name of a node of an interface backbone: its interface and its index from 0 at y = 0 upwards."""


def record_passing(path: Path) -> None:
    """The transverse reference plant (``sr03a_config()``) with the test controller and ten orders, one every 300 s
    from 300 s (``SR03A_ROWS``), recorded to `path` until :data:`PASSING_HORIZON`."""
    sys.path.insert(0, str(ROOT))
    from tests.intralogistics.plant.support import SR03A_ROWS, checked_run, orders_of, plant_with, sr03a_config

    config = sr03a_config()
    plant = plant_with(config, orders_of(config, *SR03A_ROWS))
    TraceRecorder(plant.env, path, chunk_limits=ChunkLimits(max_events=200, max_bytes=1 << 30, max_latency_s=3600.0))
    with generate.fixed_volatile_metadata():
        checked_run(plant, steps=500_000, until=PASSING_HORIZON)()
        plant.env.close()
    assert plant.env.failure is None, plant.env.failure


def backbone_arcs(layout: Plain) -> set[tuple[str, str]]:
    """The arcs of `layout` that join two nodes of a backbone and let vehicles pass."""
    return {
        (arc["source"], arc["target"])
        for arc in layout["network"]["graph"]["arcs"]
        if arc["passing"] and BACKBONE_NODE.fullmatch(arc["source"]) and BACKBONE_NODE.fullmatch(arc["target"])
    }


def passing_pair(state: Plain, t: float, arcs: set[tuple[str, str]]) -> tuple[str, str] | None:
    """The two vehicles under way at `t` in opposite directions on one arc of `arcs` (a vehicle is under way from its
    motion's start to its end), the one that goes from the node of the lower name first; None when there are none."""
    under_way: dict[tuple[str, str], str] = {}
    for vehicle, fields in sorted(state.items()):
        motion = fields.get("motion") if fields["$kind"] == "agv" else None
        if motion is not None and motion["t_start"] <= t < motion["t_end"]:
            under_way.setdefault((motion["from"], motion["to"]), vehicle)
    for (a, b), vehicle in under_way.items():
        if (a, b) in arcs and a < b and (b, a) in under_way:
            return vehicle, under_way[(b, a)]
    return None


def passing_filled(state: Plain, t: float, arcs: set[tuple[str, str]]) -> bool:
    """Two vehicles move in opposite directions on one arc of a backbone at `t`."""
    return passing_pair(state, t, arcs) is not None


def passing_frame(recording: Recording) -> Plain:
    """The frame of :func:`record_passing` at the first whole second at which :func:`passing_filled` holds."""
    assert recording.layout is not None
    arcs = backbone_arcs(recording.layout)
    for second in range(math.floor(PASSING_HORIZON) + 1):
        if passing_filled(recording.state((float(second), LARGE_SEQ)), float(second), arcs):
            return frame_of(recording, float(second))
    raise SystemExit("no whole second of the transverse plant's run has two vehicles passing on a backbone")


def check_passing(frame: Plain) -> None:
    """At 797 s AB-3 goes from A:1 to A:2 and AB-2 from A:2 to A:1, both on the arc of the first interface backbone that
    passes in both directions, in the transverse plant, with the four vehicles of the AB fleet and the two of C."""
    state = frame["state"]
    assert frame["time"] == 797.0, frame["time"]
    assert passing_pair(state, 797.0, backbone_arcs(frame["layout"])) == ("AB-3", "AB-2")
    moves = {
        vehicle: (state[vehicle]["motion"]["from"], state[vehicle]["motion"]["to"]) for vehicle in ("AB-2", "AB-3")
    }
    assert moves == {"AB-3": ("A:1", "A:2"), "AB-2": ("A:2", "A:1")}, moves
    arcs = {(arc["source"], arc["target"]): arc["passing"] for arc in frame["layout"]["network"]["graph"]["arcs"]}
    assert arcs[("A:1", "A:2")] and arcs[("A:2", "A:1")]
    vehicles = sorted(k for k, fields in state.items() if fields["$kind"] == "agv")
    assert vehicles == ["AB-1", "AB-2", "AB-3", "AB-4", "C-1", "C-2"], vehicles


# ---------------------------------------------------------------------------------------------------------
# The sprites fixture: hand-built, no simulation
# ---------------------------------------------------------------------------------------------------------


def sprites_frame() -> Plain:
    """Every sprite and every unusual case of the map's shown states in one frame (time 50), on a row of 12 nodes
    7 m apart."""
    step, ids = 7.0, [f"n{i}" for i in range(12)]
    nodes = {n: (i * step, 0.0) for i, n in enumerate(ids)}

    def arcs(a: str, b: str, *, both: bool, passing: bool = False) -> list[Plain]:
        length = step
        pairs = [(a, b), (b, a)] if both else [(a, b)]
        return [{"length": length, "passing": passing, "source": s, "speed_limit": None, "target": t} for s, t in pairs]

    graph_arcs = [
        *arcs("n0", "n1", both=False),  # one-way
        *arcs("n1", "n2", both=True),  # two-way
        *arcs("n2", "n3", both=True, passing=True),  # two-way and passing
        *arcs("n3", "n4", both=False),  # one-way
        *arcs("n4", "n5", both=False, passing=True),  # one-way and passing
        *arcs("n5", "n6", both=True),
        *arcs("n6", "n7", both=True),
        *arcs("n7", "n8", both=True),
        *arcs("n8", "n9", both=False),
        *arcs("n9", "n10", both=True),
        *arcs("n10", "n11", both=True),
    ]
    hostile = "</script><img src=x onerror=alert(1)>"
    long_label = "0123456789" * 50
    rtl = "‮evil‏ label שלום"  # noqa: PLE2502

    def vehicle(
        label: str,
        node: str,
        status: str,
        *,
        heading: float | None = 0.0,
        wait: Plain | None = None,
        route: Plain | None = None,
        motion: Plain | None = None,
        pallet: str | None = None,
        mission: Plain | None = None,
    ) -> Plain:
        return {
            "$kind": "agv",
            "battery": 80.0,
            "battery_capacity": 100.0,
            "fleet": "fleet",
            "heading": heading,
            "label": label,
            "mission": mission,
            "motion": motion,
            "node": node,
            "pallet": pallet,
            "route": route,
            "state": status,
            "wait": wait,
        }

    vehicles: dict[str, Plain] = {
        # one vehicle for each shown state of the map, then the unusual cases; A1 keeps the 0.18.0 state that the map
        # still draws for older recordings
        "A1": vehicle(
            "A1", "n1", "STRANDED", wait={"blockers": ["A2"], "node": "n2", "resources": ["n1~n2"], "since": 40.0}
        ),
        "A2": vehicle(
            "A2",
            "n2",
            "TRAFFIC_WAIT",
            wait={"blockers": ["A3"], "node": "n3", "resources": ["n2~n3", "n3"], "since": 44.5},
        ),
        "A3": vehicle(
            "A3",
            "n3",
            "LOADED_TRAVEL",
            pallet="pallet-9",
            mission={
                "destination": "Dock/1",
                "id": "mission-3",
                "origin": "Store/2",
                "pallet": "pallet-9",
                "state": "loaded_travel",
            },
            motion={"description": {"curve": "linear"}, "from": "n3", "t_end": 60.0, "t_start": 45.0, "to": "n4"},
            route={
                "destination": "n11",
                "nodes": ["n3", "n4", "n5", "n6", "n7", "n8", "n9", "n10", "n11"],
                "reason": "travel",
            },
        ),  # fmt: skip
        "A4": vehicle("A4", "n9", "SERVICE", heading=0.0),
        "A5": vehicle("A5", "n0", "IDLE", heading=None),
        "A6": vehicle("A6", "n8", "CHARGING", heading=1.5707963267948966),
        "A7": vehicle(
            "A7",
            "n5",
            "UNLOADED_TRAVEL",
            heading=0.0,
            route={"destination": "n7", "nodes": ["n5", "n6", "n7"], "reason": "travel"},
        ),  # fmt: skip
        "A8": vehicle("A8", "n4", "REBOOTING"),  # a state the table does not know
        "P1": vehicle("P1", "n6", "IDLE"),
        "P2": vehicle("P2", "n6", "IDLE"),
        "P3": vehicle("P3", "n6", "IDLE"),
        "H1": vehicle(hostile, "n11", "IDLE"),
        "H2": vehicle(long_label, "n7", "IDLE"),
        "H3": vehicle(rtl, "n10", "SERVICE", heading=3.141592653589793),
    }
    node_states = {
        n: {"$kind": "node", "agvs": [], "label": n, "reserved_by": [], "x": x, "y": y} for n, (x, y) in nodes.items()
    }
    for vid, v in vehicles.items():
        node_states[v["node"]]["agvs"].append(vid)
    node_states["n2"]["reserved_by"] = ["A2"]
    segments = {
        "n1~n2": {
            "$kind": "segment",
            "backward": [],
            "forward": ["A1"],
            "label": "n1~n2",
            "length": step,
            "source": "n1",
            "target": "n2",
        },  # fmt: skip
        "n3~n4": {
            "$kind": "segment",
            "backward": [],
            "forward": ["A3"],
            "label": "n3~n4",
            "length": step,
            "source": "n3",
            "target": "n4",
        },  # fmt: skip
    }

    def buffer(name: str, capacity: int, held: dict[int, tuple[str, str]], reserved: dict[int, str]) -> Plain:
        """A buffer's recorded state: `held` maps a position index to its pallet and SKU."""
        return {
            "$kind": "buffer",
            "capacity": capacity,
            "exits": {},
            "label": name,
            "pallets": {f"{name}/{i}": pallet for i, (pallet, _) in held.items()},
            "reserved": {f"{name}/{i}": mission for i, mission in reserved.items()},
            "skus": {f"{name}/{i}": sku for i, (_, sku) in held.items()},
        }

    facilities = {
        # Store holds three of its five positions (its bar three fifths full); A3 carries pallet-9 of Store/2 to Dock/1
        "Store": buffer(
            "Store", 5, {0: ("pallet-0", "bolts"), 1: ("pallet-1", "nuts"), 3: ("pallet-3", "washers")}, {}
        ),
        "Dock": buffer("Dock", 4, {0: ("pallet-5", "bolts")}, {1: "mission-3"}),
        "Lot": {"$kind": "parking_area", "capacity": 4, "label": "Lot", "parked": ["P1", "P2", "P3"]},
        "Charger-A": {
            "$kind": "charging_station",
            "label": "Charger-A",
            "slots": 2,
            "slots_in_use": 1,
        },
        "Charger-B": {
            "$kind": "charging_station",
            "label": "Charger-B",
            "slots": 1,
            "slots_in_use": 0,
        },
        "Belt": {"$kind": "conveyor", "label": "Belt", "speed": 0.5},
        "fleet": {
            "$kind": "fleet",
            "deadlocks": 0,
            "label": "fleet",
            "stuck_waits": 0,
            "waits": 2,
        },  # fmt: skip
        # no placement: its glyph is neither drawn nor picked on the map
        "coordinator": {"$kind": "coordinator", "label": "coordinator", "requests": ["request-1", "request-2"]},
    }
    state: Plain = {**node_states, **segments, **vehicles, **facilities}

    initial: Plain = {k: json.loads(json.dumps(v)) for k, v in state.items()}
    for fields in initial.values():
        if fields["$kind"] == "agv":
            fields.update(heading=None, mission=None, motion=None, pallet=None, route=None, state="IDLE", wait=None)
        elif fields["$kind"] in {"segment"}:
            fields.update(backward=[], forward=[])
        elif fields["$kind"] == "node":
            fields["reserved_by"] = []
        elif fields["$kind"] == "parking_area":
            fields["parked"] = []
        elif fields["$kind"] == "fleet":
            fields["waits"] = 0
        elif fields["$kind"] == "coordinator":
            fields["requests"] = []
        elif fields["$kind"] == "buffer":
            fields["reserved"] = {}
    for name in ("Charger-A",):
        initial[name]["slots_in_use"] = 0

    # layout: nodes at their graph position, the vehicles on their first node, facilities beside their bays
    def placement(kind: str, position: tuple[float, float], width: float, depth: float) -> Plain:
        return {
            "footprint": {"depth": depth, "height": 0.0, "width": width},
            "kind": kind,
            "obstacle": False,
            "ports": {},
            "position": [position[0], position[1], 0.0],
            "rotation": 0.0,
            "visual": {},
        }

    placements: Plain = {n: placement("node", xy, 0.1, 0.1) for n, xy in nodes.items()}
    targets: Plain = {
        n: {"explicitly_named": True, "explicitly_placed": False, "graph_position": [*xy, 0.0], "kind": "node"}
        for n, xy in nodes.items()
    }
    for vid, v in vehicles.items():
        placements[vid] = placement("agv", nodes[v["node"]], 1.2, 0.6)
        targets[vid] = {
            "explicitly_named": True, "explicitly_placed": False, "kind": "agv", "node_id": v["node"],
            "size": [1.2, 0.6],
        }  # fmt: skip
    bindings: Plain = {}

    def bind(key: str, node: str) -> None:
        bindings[key] = {"address": {"id": node, "kind": "explicit"}, "endpoint": node}

    # Store: node n9 (neighbours n8 one-way in and n10), direction +y when the mean is zero; here the mean of the unit
    # vectors (-1, 0) and (1, 0) is zero: (63, 0) + 1.5 * (0, 1) = (63, 1.5). Dock: node n11, neighbour n10: direction
    # (1, 0): (77, 0) + 1.5 * (1, 0) = (78.5, 0). Lot is centred on n6, both chargers on n8.
    facility_places = {
        "Store": ("buffer", (63.0, 1.5), 1.0, 1.0, ["n9"]),
        "Dock": ("buffer", (78.5, 0.0), 1.0, 1.0, ["n11"]),
        "Lot": ("parking_area", (42.0, 0.0), 3.0, 3.0, ["n6"]),
        "Charger-A": ("charging_station", (56.0, 0.0), 3.0, 3.0, ["n8"]),
        "Charger-B": ("charging_station", (56.0, 0.0), 3.0, 3.0, ["n8"]),
    }
    for name, (kind, xy, width, depth, node_ids) in facility_places.items():
        placements[name] = placement(kind, xy, width, depth)
        targets[name] = {"explicitly_named": True, "explicitly_placed": False, "kind": kind, "node_ids": node_ids}
    bind("Store:node", "n9")
    bind("Dock:node", "n11")
    bind("Lot:node", "n6")
    bind("Charger-A:node", "n8")
    bind("Charger-B:node", "n8")
    placements["Belt"] = placement("conveyor", (20.0, -6.0), 6.0, 1.0)
    targets["Belt"] = {"explicitly_named": True, "explicitly_placed": True, "kind": "conveyor"}

    layout = {
        "bindings": bindings,
        "network": {
            "graph": {
                "arcs": graph_arcs,
                "nodes": [{"capacity": None, "id": n, "position": [*xy, 0.0]} for n, xy in nodes.items()],
            }
        },
        "resolved": {"placements": placements, "schema_version": "1.1"},
        "schema_version": "1.1",
        "targets": targets,
    }
    return {"cursor": [50.0, 100], "initialState": initial, "layout": layout, "state": state, "time": 50.0}


# ---------------------------------------------------------------------------------------------------------
# The warehouse-sprites fixture: hand-built, no simulation
# ---------------------------------------------------------------------------------------------------------


def warehouse_sprites_frame() -> Plain:
    """The racks, staging area, docks with a truck, stands, buffer and production lines of the warehouse kinds in one
    frame (time 50), on a row of nodes along y = 0 joined by two-way strips.

    The placements are written by hand: the layout's rule would place a facility above a node inside a straight row
    (+y), and these sit where the drawings are easiest to read (the docks and the small kinds below the row, the racks
    and the staging area on their nodes). The outlines of the rack, staging area and dock targets are computed with
    ``outline_box``, the function the components' own outline rules end in, and the three that the plan states are
    asserted against its numbers.
    """
    nodes: dict[str, tuple[float, float]] = {}

    def node(name: str, x: float, y: float = 0.0) -> str:
        nodes[name] = (x, y)
        return name

    r1_nodes = [node(f"R1a{i}", 1.25 * i) for i in range(4)]
    r2_nodes = [node("R2a0", 8.0), node("R2a1", 8.0, 1.25), node("R2a2", 8.0, 2.5)]
    sa_start = [node(f"SA1s{r}", 11.75, 0.75 * r) for r in range(2)]
    sa_cells = [node(f"SA1p{r}{c}", 13.0 + 1.25 * c, 0.75 * r) for r in range(2) for c in range(3)]
    sa_end = [node(f"SA1e{r}", 16.75, 0.75 * r) for r in range(2)]
    for name, x in (("D1n", 22.0), ("D2n", 28.0), ("S1n", 34.0), ("S2n", 36.0), ("B1n", 40.0)):
        node(name, x)
    for i in range(4):
        node(f"Q{i + 1}", 41.0 + 1.25 * i)
    for name, x in (("L1n", 46.0), ("L2n", 52.0), ("L3n", 58.0)):
        node(name, x)

    # the row along y = 0 (the area's row 0 runs between its access nodes), the rack's second aisle, the area's row 1
    row = [*r1_nodes, "R2a0", "SA1s0", *sa_cells[:3], "SA1e0"]
    row += ["D1n", "D2n", "S1n", "S2n", "B1n", "Q1", "Q2", "Q3", "Q4", "L1n", "L2n", "L3n"]
    side_strips = [
        *zip(r2_nodes, r2_nodes[1:], strict=False),
        ("SA1s1", "SA1p10"),
        *zip(sa_cells[3:], sa_cells[4:], strict=False),
        ("SA1p12", "SA1e1"),
        ("SA1s0", "SA1s1"),
        ("SA1e0", "SA1e1"),
    ]

    def strip(a: str, b: str) -> list[Plain]:
        (ax, ay), (bx, by) = nodes[a], nodes[b]
        length = math.hypot(bx - ax, by - ay)
        return [
            {"length": length, "passing": False, "source": s, "speed_limit": None, "target": t}
            for s, t in ((a, b), (b, a))
        ]

    graph_arcs = [arc for a, b in [*zip(row, row[1:], strict=False), *side_strips] for arc in strip(a, b)]

    def maps(
        prefix: str, pallets: dict[int, tuple[str, str]], reserved: dict[int, str], exits: dict[int, str]
    ) -> Plain:
        """The four maps of a holder: pallets and SKUs by position index, reserving and exit-reserving missions."""
        return {
            "pallets": {f"{prefix}/{i}": pallet for i, (pallet, _) in pallets.items()},
            "skus": {f"{prefix}/{i}": sku for i, (_, sku) in pallets.items()},
            "reserved": {f"{prefix}/{i}": m for i, m in reserved.items()},
            "exits": {f"{prefix}/{i}": m for i, m in exits.items()},
        }

    hostile = "</script><img src=x onerror=alert(1)>"
    state: Plain = {
        name: {"$kind": "node", "agvs": [], "label": name, "reserved_by": [], "x": x, "y": y}
        for name, (x, y) in nodes.items()
    }

    def vehicle(
        label: str,
        node_id: str,
        status: str,
        *,
        heading: float = 0.0,
        battery: float = 80.0,
        wait: Plain | None = None,
        route: Plain | None = None,
        motion: Plain | None = None,
        pallet: str | None = None,
        mission: Plain | None = None,
    ) -> Plain:
        return {
            "$kind": "agv",
            "battery": battery,
            "battery_capacity": 100.0,
            "fleet": "F",
            "heading": heading,
            "label": label,
            "mission": mission,
            "motion": motion,
            "node": node_id,
            "pallet": pallet,
            "queue": [],
            "route": route,
            "state": status,
            "wait": wait,
        }

    def mission(mid: str, pallet: str, origin: str, destination: str, status: str) -> Plain:
        return {"destination": destination, "id": mid, "origin": origin, "pallet": pallet, "state": status}

    vehicles: dict[str, Plain] = {
        "A9": vehicle("A9", "D2n", "SERVICE", mission=mission("m-9", "P-40", "SA1/2", "T1/3", "leaving")),
        "A10": vehicle(
            "A10",
            "D1n",
            "LOADED_TRAVEL",
            heading=math.pi,
            pallet="P-30",
            mission=mission("m-1", "P-30", "R1/9", "SA1/4", "loaded_travel"),
            motion={"description": {"curve": "linear"}, "from": "D1n", "t_end": 55.0, "t_start": 45.0, "to": "SA1e0"},
            route={"destination": "SA1p11", "nodes": ["D1n", "SA1e0", "SA1e1", "SA1p12", "SA1p11"], "reason": "travel"},
        ),
        "A11": vehicle(
            "A11", "S1n", "UNLOADED_TRAVEL", mission=mission("m-2", "P-31", "R1/3", "SA1/5", "unloaded_travel")
        ),
        "A12": vehicle(
            "A12",
            "R1a2",
            "SERVICE",
            heading=math.pi / 2,
            mission=mission("m-3", "P-32", "R1/12", "SA1/3", "picking_up"),
        ),
        # no mission and no route on the next four: no route of A13 to A16 ends on a node of R1, which would make the
        # vehicle one of R1's related entities
        "A13": vehicle("A13", "Q1", "CHARGING_WAIT", battery=12.0),
        "A14": vehicle("A14", "Q2", "OPERATIONAL_WAIT"),
        "A15": vehicle(
            "A15",
            "Q3",
            "TRAFFIC_WAIT",
            wait={"blockers": ["A14"], "node": "R1a1", "resources": ["R1a1"], "since": 47.0},
        ),
        "A16": vehicle("A16", "Q4", "IDLE"),
    }
    for vid, v in vehicles.items():
        state[v["node"]]["agvs"].append(vid)
    state.update(vehicles)
    state["F"] = {"$kind": "fleet", "deadlocks": 0, "label": "F", "stuck_waits": 0, "waits": 1}

    # holders: the pallets are P-<n>; the carried ones (P-30, the missions' P-31) are on no holder
    state["R1"] = {
        "$kind": "rack",
        **maps(
            "R1",
            {0: ("P-1", "A"), 1: ("P-2", "A"), 5: ("P-3", "B"), 12: ("P-32", "A")},
            {7: "m-6"},
            {12: "m-3"},
        ),
        "aisle_width": 3.0,
        "bay_width": 1.25,
        "capacity": 24,
        "depth": 1.0,
        "label": "R1",
        "levels": [0.0, 1.5, 3.0],
        "places_per_span": 2,
        "serving": {"R1/12": "A12"},
        "sides": ["left", "right"],
        "verticals": 4,
    }
    state["R2"] = {
        "$kind": "rack",
        **maps("R2", {}, {}, {}),
        "aisle_width": 3.0,
        "bay_width": 1.25,
        "capacity": 3,
        "depth": 1.0,
        "label": hostile,
        "levels": [0.0],
        "places_per_span": 1,
        "serving": {},
        "sides": ["left"],
        "verticals": 3,
    }
    state["SA1"] = {
        "$kind": "staging_area",
        **maps("SA1", {0: ("P-5", "A"), 1: ("P-6", "B")}, {4: "m-1"}, {}),
        "capacity": 6,
        "columns": 3,
        "drop_off": "start",
        "label": "SA1",
        "pick_up": "end",
        "rows": 2,
    }
    state["D1"] = {"$kind": "dock", "label": "D1", "length": 13.6, "truck": None, "width": 2.4}
    state["D2"] = {"$kind": "dock", "label": "D2", "length": 13.6, "truck": "T1", "width": 2.4}
    state["T1"] = {  # created during the run: not in the initial state
        "$kind": "truck",
        **maps("T1", {0: ("P-13", "A"), 1: ("P-14", "A"), 2: ("P-15", "A"), 3: ("P-40", "B")}, {}, {}),
        "capacity": 6,
        "dock": "D2",
        "inside": "A9",
        "label": "T1",
    }
    state["S1"] = {"$kind": "stand", **maps("S1", {0: ("P-7", "A")}, {}, {}), "capacity": 1, "label": "S1"}
    state["S2"] = {"$kind": "stand", **maps("S2", {}, {0: "m-4"}, {}), "capacity": 1, "label": "S2"}
    state["B1"] = {
        "$kind": "buffer",
        **maps("B1", {0: ("P-10", "A"), 1: ("P-11", "A"), 2: ("P-12", "B")}, {}, {}),
        "capacity": 5,
        "label": "B1",
    }
    lines = {
        "L1": ("producing", {"id": "b-1", "order": "o-1", "sku": "A", "quantity": 3, "produced": 1}, 45.0, 55.0, {}),
        "L2": (
            "awaiting_pickup",
            {"id": "b-2", "order": "o-1", "sku": "B", "quantity": 2, "produced": 1},
            48.0,
            None,
            {0: ("P-20", "B")},
        ),
        "L3": ("free", None, 0.0, None, {}),
    }
    for index, (name, (status, batch, since, until, output)) in enumerate(lines.items(), start=1):
        state[name] = {
            "$kind": "production_line",
            "batch": batch,
            "index": index,
            "label": name,
            "since": since,
            "stand": f"{name}s",
            "state": status,
            "until": until,
        }
        state[f"{name}s"] = {
            "$kind": "stand",
            **maps(f"{name}s", output, {}, {}),
            "capacity": 1,
            "label": f"{name}s",
        }

    initial: Plain = {k: json.loads(json.dumps(v)) for k, v in state.items() if k != "T1"}
    for fields in initial.values():
        kind = fields["$kind"]
        if kind == "agv":
            fields.update(heading=None, mission=None, motion=None, pallet=None, route=None, state="IDLE", wait=None)
        elif kind == "node":
            fields["reserved_by"] = []
        elif kind == "fleet":
            fields["waits"] = 0
        elif kind == "dock":
            fields["truck"] = None
        elif kind == "production_line":
            fields.update(batch=None, since=0.0, state="free", until=None)
        elif kind in {"rack", "staging_area", "stand", "buffer"}:
            for name in ("pallets", "skus", "reserved", "exits"):
                fields[name] = {}
            if kind == "rack":
                fields["serving"] = {}

    # layout
    def placement(kind: str, position: tuple[float, float], width: float, depth: float, rotation: float = 0.0) -> Plain:
        return {
            "footprint": {"depth": depth, "height": 0.0, "width": width},
            "kind": kind,
            "obstacle": False,
            "ports": {},
            "position": [position[0], position[1], 0.0],
            "rotation": rotation,
            "visual": {},
        }

    def corners(
        origin: tuple[float, float], heading: float, along: tuple[float, float], across: tuple[float, float]
    ) -> list[list[float]]:
        box = outline_box(Point(*origin), heading, along, across)
        return [[p.x, p.y, 0.0] for p in box]

    r1_outline = corners(nodes["R1a0"], 0.0, (-0.625, 4.375), (-2.5, 2.5))
    r2_outline = corners(nodes["R2a0"], 90.0, (-0.625, 3.125), (-1.5, 2.5))
    sa_outline = corners(nodes["SA1p00"], 0.0, (-0.875, 3.375), (-0.5, 1.25))
    d_outlines = {name: corners(nodes[f"{name}n"], 270.0, (0.0, 13.6), (-1.2, 1.2)) for name in ("D1", "D2")}
    assert r1_outline == [[-0.625, -2.5, 0.0], [4.375, -2.5, 0.0], [4.375, 2.5, 0.0], [-0.625, 2.5, 0.0]], r1_outline
    assert r2_outline == [[9.5, -0.625, 0.0], [9.5, 3.125, 0.0], [5.5, 3.125, 0.0], [5.5, -0.625, 0.0]], r2_outline
    assert sa_outline == [[12.125, -0.5, 0.0], [16.375, -0.5, 0.0], [16.375, 1.25, 0.0], [12.125, 1.25, 0.0]], (
        sa_outline
    )

    placements: Plain = {n: placement("node", xy, 0.1, 0.1) for n, xy in nodes.items()}
    targets: Plain = {
        n: {"explicitly_named": True, "explicitly_placed": False, "graph_position": [*xy, 0.0], "kind": "node"}
        for n, xy in nodes.items()
    }
    bindings: Plain = {}

    def bind(key: str, node_id: str) -> None:
        bindings[key] = {"address": {"id": node_id, "kind": "explicit"}, "endpoint": node_id}

    def facility(
        name: str, kind: str, node_ids: list[str], place: Plain, outline: list[list[float]] | None = None
    ) -> None:
        placements[name] = place
        targets[name] = {"explicitly_named": True, "explicitly_placed": False, "kind": kind, "node_ids": node_ids}
        if outline is not None:
            targets[name]["outline"] = outline

    for vid, v in vehicles.items():
        placements[vid] = placement("agv", nodes[v["node"]], 1.2, 0.6)
        targets[vid] = {
            "explicitly_named": True, "explicitly_placed": False, "kind": "agv", "node_id": v["node"],
            "size": [1.2, 0.6],
        }  # fmt: skip

    # the rack's aisle nodes, the area's position nodes and then its access nodes (start of row r at 2r, end at 2r + 1)
    for i, n in enumerate(r1_nodes):
        bind(f"R1:aisle/{i}", n)
    for i, n in enumerate(r2_nodes):
        bind(f"R2:aisle/{i}", n)
    access = [n for r in range(2) for n in (sa_start[r], sa_end[r])]
    for i, n in enumerate(sa_cells):
        bind(f"SA1:positions/{i}", n)
    for i, n in enumerate(access):
        bind(f"SA1:access/{i}", n)
    facility("R1", "rack", r1_nodes, placement("rack", (1.875, 0.0), 5.0, 5.0), r1_outline)
    facility("R2", "rack", r2_nodes, placement("rack", (7.5, 1.25), 3.75, 4.0, 90.0), r2_outline)
    facility(
        "SA1", "staging_area", [*sa_cells, *access], placement("staging_area", (14.25, 0.375), 4.25, 1.75), sa_outline
    )
    for name in ("D1", "D2"):
        x = nodes[f"{name}n"][0]
        facility(name, "dock", [f"{name}n"], placement("dock", (x, -6.8), 13.6, 2.4, 270.0), d_outlines[name])
        bind(f"{name}:node", f"{name}n")
    for name, kind, x, size in (
        ("S1", "stand", 34.0, (1.0, 1.0)),
        ("S2", "stand", 36.0, (1.0, 1.0)),
        ("B1", "buffer", 40.0, (1.0, 1.0)),
        ("L1", "production_line", 46.0, (4.0, 1.5)),
        ("L2", "production_line", 52.0, (4.0, 1.5)),
        ("L3", "production_line", 58.0, (4.0, 1.5)),
        # a line's stand shares its node and, as a real layout places it, the line's position
        ("L1s", "stand", 46.0, (1.0, 1.0)),
        ("L2s", "stand", 52.0, (1.0, 1.0)),
        ("L3s", "stand", 58.0, (1.0, 1.0)),
    ):
        node_id = f"{name[:2]}n"
        facility(name, kind, [node_id], placement(kind, (x, -1.5), *size))
        bind(f"{name}:node", node_id)

    layout = {
        "bindings": bindings,
        "network": {
            "graph": {
                "arcs": graph_arcs,
                "nodes": [{"capacity": None, "id": n, "position": [*xy, 0.0]} for n, xy in nodes.items()],
            }
        },
        "resolved": {"placements": placements, "schema_version": "1.0"},
        "schema_version": "1.2",
        "targets": targets,
    }
    return {"cursor": [50.0, 100], "initialState": initial, "layout": layout, "state": state, "time": 50.0}


# ---------------------------------------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------------------------------------


def waiting_moving_idle(state: Plain) -> bool:
    """One vehicle waiting, one moving and one idle (the first shown state of the map that applies decides)."""
    shown: list[str] = []
    for fields in state.values():
        if fields["$kind"] != "agv":
            continue
        if fields["wait"] is not None:
            shown.append("waiting")
        elif fields["motion"] is not None:
            shown.append("moving")
        elif fields["state"] == "IDLE":
            shown.append("idle")
        else:
            shown.append("other")
    return sorted(shown) == ["idle", "moving", "waiting"]


def dump(document: Plain) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the frame fixtures of the Studio map.")
    parser.add_argument("--out", type=Path, default=OUT, help="output directory")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    frames: dict[str, Plain] = {}

    with tempfile.TemporaryDirectory() as tmp:
        corridor = Path(tmp) / "corridor.simtrace"
        advanced = Path(tmp) / "advanced.simtrace"
        production = Path(tmp) / "production.simtrace"
        bare = Path(tmp) / "bare.simtrace"
        simple = Path(tmp) / "simple.simtrace"
        intermediate = Path(tmp) / "intermediate.simtrace"
        components = Path(tmp) / "components.simtrace"
        plant = Path(tmp) / "plant.simtrace"
        yard = Path(tmp) / "yard.simtrace"
        passing = Path(tmp) / "passing.simtrace"
        record_main(corridor, "intralogistics_traffic", seed=19)
        with without_node_ids():
            record_main(bare, "intralogistics_traffic", seed=19)
        record_main(advanced, "intralogistics_advanced", seed=42, plot=False)
        record_main(simple, "intralogistics_simple", seed=0)
        record_main(intermediate, "intralogistics_intermediate", seed=0, plot=False)
        record_main(components, "intralogistics_components", seed=19)
        record_main(plant, "plant_warehouse", seed=19)
        sys.path.insert(0, str(generate.EXAMPLES))
        import studio_recording

        studio_recording.record(production, "shop")

        c, a, p = Recording(corridor), Recording(advanced), Recording(production)
        assert c.layout is not None and a.layout is not None

        corridor_wait = frame_of(c, 128.0)
        check_corridor(corridor_wait)
        frames["corridor-wait"] = corridor_wait

        # the first whole second in 700..715 with one vehicle waiting, one moving and one idle
        found: float | None = None
        for second in range(700, 716):
            if waiting_moving_idle(frame_of(c, float(second))["state"]):
                found = float(second)
                break
        if found is None:
            raise SystemExit("no whole second in 700..715 has one vehicle waiting, one moving and one idle")
        print(f"corridor-idle: t = {found}")
        frames["corridor-idle"] = frame_of(c, found)

        # AGV-3 charges from 11565.6 s to 11647.9 s
        advanced_frame = frame_of(a, 11600.0)
        check_advanced(advanced_frame)
        frames["advanced-charging"] = advanced_frame

        # the two other examples, at an instant with every vehicle loaded and moving
        simple_frame = frame_of(Recording(simple), 12.0)
        check_moving(simple_frame, dict.fromkeys(("vehicle-0", "vehicle-1"), ("LOADED_TRAVEL", "N1", "N2")))
        frames["simple-moving"] = simple_frame
        intermediate_frame = frame_of(Recording(intermediate), 78.0)
        check_moving(
            intermediate_frame,
            {
                "AGV-1": ("LOADED_TRAVEL", "C3", "FG_IN"),
                "AGV-2": ("LOADED_TRAVEL", "C1", "C2"),
                "AGV-3": ("LOADED_TRAVEL", "C1", "C2"),
            },
        )
        frames["intermediate-moving"] = intermediate_frame

        two_fleets = json.loads(json.dumps(corridor_wait))
        two_fleets["state"]["AGV-3"]["fleet"] = "shuttles"
        frames["two-fleets"] = two_fleets

        frames["bare-layout"] = uncounted(unrouted(frame_of(Recording(bare), 128.0)))
        frames["bare-layout"]["layout"] = unsized(frames["bare-layout"]["layout"])
        no_layout = json.loads(json.dumps(corridor_wait))
        no_layout["layout"] = None
        frames["no-layout"] = no_layout
        frames["production"] = frame_of(p, 60.0)
        frames["sprites"] = sprites_frame()
        frames["warehouse-sprites"] = warehouse_sprites_frame()
        # the second truck loading, its fourth pallet in, with every fleet at work
        components_frame = frame_of(Recording(components), 1340.0)
        check_components(components_frame)
        frames["components"] = components_frame
        # the reference plant with every holder filled
        plant_warehouse = plant_frame(Recording(plant))
        print(f"plant: t = {plant_warehouse['time']}")
        check_plant(plant_warehouse)
        frames["plant"] = plant_warehouse
        # trucks waiting in the yard and an open order past its deadline; recorded last, as it imports the tests'
        # plant support
        record_yard(yard)
        plant_yard = yard_frame(Recording(yard))
        print(f"plant-yard: t = {plant_yard['time']}")
        check_yard(plant_yard)
        frames["plant-yard"] = plant_yard
        # vehicles passing each other on a backbone
        record_passing(passing)
        plant_passing = passing_frame(Recording(passing))
        print(f"plant-passing: t = {plant_passing['time']}")
        check_passing(plant_passing)
        frames["plant-passing"] = plant_passing

        for name in ("corridor-wait", "corridor-idle"):
            for vid, fields in sorted(frames[name]["state"].items()):
                if fields["$kind"] == "agv":
                    route = fields.get("route")
                    shown = None if route is None else {"destination": route["destination"], "nodes": route["nodes"]}
                    print(f"{name} {vid}: node={fields['node']} state={fields['state']} route={shown}")

    for name, frame in frames.items():
        (args.out / f"{name}.json").write_text(dump(frame), encoding="utf-8")
        print(args.out / f"{name}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
