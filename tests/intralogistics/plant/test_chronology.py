"""AC-55: SR-01's order 1 against the chronology derived by hand (Task 39, P3-D11, before any plant code; 45 of its
171 events moved by 6.3 s with W72, a shift observed in a run first and derived after, see the fixture's ``source``;
`fixtures/sr01_order1_chronology.json`, the acceptance record's "SR-01 order 1 chronology"): its 171 events at the
derived instants and in the derived order within each instant, its missions, its counts and its KPIs.

The fixture numbers pallets and A and B missions from 1; the generic ids count from 0 (``pallet-0``, ``mission-0``):
the comparison maps them and leaves the fixture as derived. The test policies run with W77's aisle rule off, since the
hand derivation has no such rule (design W77). Times are compared to an absolute 1e-9 s, fixed here.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.events import (
    AgvStateChanged,
    MissionConcluded,
    MissionConfirmed,
    MissionStarted,
    MissionStateChanged,
    PalletCreated,
    PalletMoved,
    ServicePhase,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
    TruckDeparted,
)
from simulatte.intralogistics.plant import (
    AreaFreed,
    BatchAssigned,
    BatchCompleted,
    ColumnDone,
    ColumnOpened,
    OrderAssigned,
    OrderCompleted,
    OrderIssued,
    OrderReleased,
    ProductionStarted,
    TruckAdmitted,
    TruckYardArrived,
    mission_type,
)
from tests.intralogistics.plant.support import approx, sr01_config
from tests.intralogistics.plant.test_sr01 import STEPS, Recorded, run_sr01

FIXTURE = Path(__file__).parent / "fixtures" / "sr01_order1_chronology.json"

Key = tuple[str, str]
"""A fixture event's label and subject."""

ARRIVALS = ("picking_up", "dropping_off", "leaving")
"""The mission states whose ``mission.state_changed`` the chronology names: the arrivals at the service nodes (no lock
is contended in order 1, so each is the start of its service) and the start of a C mission's travel out."""

KPI_HORIZON = 2400.5
"""The horizon of the run whose KPIs are compared: ``O_W`` is order 1 alone (its deadline is 2400, order 2's 3000)."""


def _shifted(ident: str) -> str:
    """The fixture's id of a generic id counted from 0: ``pallet-0`` is the fixture's ``pallet-1``."""
    prefix, _, number = ident.rpartition("-")
    return f"{prefix}-{int(number) + 1}"


def observed(found: Recorded, labels: dict[str, str]) -> list[tuple[str, str, float]]:
    """The run's events under the fixture's labels and subjects, in the order of emission, as ``(label, subject, t)``
    (`labels` maps each run mission id to its fixture label): the order, production and area events of order 1; each
    labelled mission's confirmation, start, arrivals, pallet on board (the ``pallet.moved`` from its origin onto the
    vehicle), pallet placed (the ``pallet.moved`` from the vehicle to its destination) and conclusion; the truck's
    phases; the waits by the mission that waits; order 1's columns and area; and the trucks."""
    seen: list[tuple[str, str, float]] = []
    moves: dict[tuple[str, str, str], tuple[str, str]] = {}
    for mission_id, label in labels.items():
        mission = found.missions[mission_id]
        pallet, agv = mission.pallet.id, mission.agv.id
        moves[(pallet, mission.origin.id, agv)] = ("mission.picked_up", label)
        moves[(pallet, agv, mission.destination.id)] = ("mission.placed", label)
    waits = iter(found.waits)  # one entry per wait event, in the same order
    started = 0
    # W100's order.staged and order.loaded are not in the derivation and are left out like every event not named
    # below; each follows the pallet.moved of its drop-off at its instant, so the fixture's sequence is unchanged.
    for e in found.events:
        t = float(e.t)
        key: Key | None = None
        if isinstance(e, OrderIssued):
            key = ("order.issued", e.order)
        elif isinstance(e, OrderReleased):
            key = ("order.released", e.order)
        elif isinstance(e, OrderAssigned):
            key = ("area.assigned", e.order)
        elif isinstance(e, BatchAssigned):
            key = ("batch.assigned", e.batch)
        elif isinstance(e, BatchCompleted):
            key = ("batch.completed", e.batch)
        elif isinstance(e, ProductionStarted):
            started += 1
            key = ("production.started", f"pallet-{started}")  # one line: the pallets in production order
        elif isinstance(e, PalletCreated):
            key = ("pallet.created", _shifted(e.pallet))
        elif isinstance(e, MissionConfirmed | MissionStarted | MissionConcluded) and e.mission in labels:
            name = {MissionConfirmed: "confirmed", MissionStarted: "started", MissionConcluded: "concluded"}[type(e)]
            key = (f"mission.{name}", labels[e.mission])
        elif isinstance(e, PalletMoved) and (e.pallet, e.source, e.target) in moves:
            key = moves[(e.pallet, e.source, e.target)]
        elif isinstance(e, MissionStateChanged) and e.mission in labels and e.state in ARRIVALS:
            key = (f"mission.{e.state}", labels[e.mission])
        elif isinstance(e, ServicePhase) and e.mission in labels and e.phase == "base" and e.holder.startswith("truck"):
            key = ("truck.travel_in_ended", labels[e.mission])
        elif isinstance(e, TrafficWaitStarted | TrafficWaitEnded):
            kind, mission_id, _, _ = next(waits)
            if mission_id in labels:
                key = (f"traffic.wait_{kind}", labels[mission_id])
        elif isinstance(e, TruckYardArrived):
            key = ("truck.arrived", f"truck-{e.order}")
        elif isinstance(e, TruckAdmitted):
            key = ("truck.admitted", e.truck)
        elif isinstance(e, ColumnOpened) and e.order == "order-1":
            key = ("column.opened", f"{e.area}/{e.column}")
        elif isinstance(e, ColumnDone) and e.order == "order-1":
            key = ("column.done", f"{e.area}/{e.column}")
        elif isinstance(e, AreaFreed) and e.order == "order-1":
            key = ("area.freed", e.area)
        elif isinstance(e, TruckDeparted):
            key = ("truck.departed", e.truck)
        elif isinstance(e, OrderCompleted):
            key = ("order.completed", e.order)
        if key is not None:
            seen.append((*key, t))
    return seen


def in_fixture_order(ran: list[Key], unordered: list[list[Key]]) -> list[Key]:
    """`ran` with each `unordered` pair put in the fixture's order: the two events must be adjacent in `ran` (one
    instant, no other event of order 1 between them), in either order."""
    keys = list(ran)
    for first, second in unordered:
        i, j = keys.index(first), keys.index(second)
        assert abs(i - j) == 1, ("an unordered pair is not adjacent", first, second, keys[min(i, j) : max(i, j) + 1])
        keys[min(i, j)], keys[max(i, j)] = first, second
    return keys


def labelled(found: Recorded, chronology: dict[str, Any], *, by_vertical: bool = False) -> dict[str, str]:
    """The run's missions of order 1 by their fixture labels, found by type and fixture pallet; each carries the
    derived vehicle, positions, nodes and (A, B) generic id. With `by_vertical`, a rack position is compared by
    (rack, vertical, level) and not by id (P4-D15: the side of a vertical is drawn and changes no time)."""
    racks = {position.id: rack for rack in found.plant.racks for position in rack.positions}

    def place(position_id: str) -> object:
        rack = racks.get(position_id) if by_vertical else None
        if rack is None:
            return position_id
        position = rack.positions[int(position_id.rpartition("/")[2])]
        return (rack.id, rack.vertical(position), rack.address(position).level)

    by_key = {(mission_type(m.origin), _shifted(m.pallet.id)): m for m in found.missions.values()}
    labels: dict[str, str] = {}
    for label, derived in chronology["missions"].items():
        mission = by_key[(derived["type"], derived["pallet"])]
        labels[mission.id] = label
        assert (mission.agv.id, place(mission.origin.id), place(mission.destination.id)) == (
            derived["vehicle"],
            place(derived["origin"]),
            place(derived["destination"]),
        ), label
        assert (mission.origin.node.id, mission.destination.node.id) == (
            derived["origin_node"],
            derived["destination_node"],
        ), label
        if derived["generic_id"] is not None:
            assert mission.id == f"mission-{int(derived['generic_id'].rpartition('-')[2]) - 1}", label
    return labels


@dataclass(frozen=True)
class Compared:
    """What :func:`compare` read: the fixture's chronology, the run's missions of order 1 by their fixture labels, and
    the run's events under those labels as ``(label, subject, t)``."""

    chronology: dict[str, Any]
    labels: dict[str, str]
    seen: list[tuple[str, str, float]]


def compare(fixture: Path, found: Recorded, *, by_vertical: bool = False) -> Compared:
    """Compare the run `found` to 3600 with the chronology of SR-01's order 1 in `fixture` (AC-55):

    - the missions carry the derived vehicles, pallets, positions (by (rack, vertical, level) for a rack position with
      `by_vertical`, P4-D15), nodes and (A, B) ids;
    - every derived event happens once, at the derived instant within 1e-9 s (fixed here, not read from the fixture);
      no other event of order 1 under these labels happens; the events' instants agree with the missions' records;
    - the events of one instant come in the fixture's order: the ``assumed_order`` groups first, each apart, so that a
      difference there is named as one (F-21, W50 for the others), then the run's whole sequence of the derived events
      equals the fixture's, each ``unordered`` pair in either order;
    - the counts agree (T-01 to T-07, A-13, A-33): missions by type, traffic waits, lane waits, operational and stuck
      waits during order 1's missions, the yard wait, the truck's pallets."""
    chronology = json.loads(fixture.read_text(encoding="utf-8"))
    events = chronology["events"]
    plant = found.plant
    labels = labelled(found, chronology, by_vertical=by_vertical)

    # the instants: each derived event once, at its time
    seen = observed(found, labels)
    times: dict[Key, list[float]] = {}
    for label, subject, t in seen:
        times.setdefault((label, subject), []).append(t)
    for event in events:
        key = (event["event"], event["subject"])
        assert times.get(key, []) == [approx(event["time"])], (key, times.get(key))
    derived = [(event["event"], event["subject"]) for event in events]
    derived_keys = set(derived)
    columns = {f"area-0.0/{column}" for column in range(1, 12)}
    order_1 = {"order-1", "order-1/S1", "order-1/S2", "truck-order-1", "area-0.0", *columns, *labels.values()}
    assert {key for key in times if key not in derived_keys and key[1] in order_1} == set()
    # the events' instants agree with the missions' own records
    for mission_id, label in labels.items():
        mission = found.missions[mission_id]
        for name, value in (
            ("confirmed", mission.confirmed_at),
            ("started", mission.started_at),
            ("picked_up", mission.picked_up_at),
            ("placed", mission.dropped_off_at),
            ("concluded", mission.concluded_at),
        ):
            assert times[(f"mission.{name}", label)] == [value], (label, name)

    # the order within an instant: the assumed groups apart, then the whole sequence
    ran = [(label, subject) for label, subject, _ in seen if (label, subject) in derived_keys]
    for group in chronology["assumed_order"]:
        keys = [(event["event"], event["subject"]) for event in group["events"]]
        assert sorted(keys, key=ran.index) == keys, ("assumed order", group["time"])
    unordered = [[(event["event"], event["subject"]) for event in pair] for pair in chronology["unordered"]]
    assert in_fixture_order(ran, unordered) == derived

    # the counts of order 1
    counts = chronology["counts"]
    kinds = Counter(derived["type"] for derived in chronology["missions"].values())
    assert (kinds["A"], kinds["B"], kinds["C"]) == (counts["missions_A"], counts["missions_B"], counts["missions_C"])
    waits = [w for w in found.waits if w[0] == "started" and w[1] in labels]
    assert len(waits) == counts["traffic_waits"]
    lanes = {lane.zone.id for area in plant.areas for lane in area.lanes()}
    assert sum(1 for w in waits if lanes & set(w[3])) == counts["lane_waits"]
    own = [found.missions[mission_id] for mission_id in labels]

    def during(agv: str, t: float) -> bool:  # while a mission of order 1 of `agv` is under way
        return any(m.agv.id == agv and m.started_at <= t <= m.concluded_at for m in own)

    operational = [
        e
        for e in found.events
        if isinstance(e, AgvStateChanged) and e.state == AGVState.OPERATIONAL_WAIT.name and during(e.agv, e.t)
    ]
    assert len(operational) == counts["operational_waits"]
    stuck = [e for e in found.events if isinstance(e, TrafficWaitStuck) and during(e.agv, e.t)]
    assert len(stuck) == counts["stuck_waits"]
    first = plant.orders()[0]
    assert first.entered_at is not None and first.actual_arrival is not None
    assert first.entered_at - first.actual_arrival == counts["yard_wait"]
    (departure,) = [e for e in found.events if isinstance(e, TruckDeparted) and e.truck == "truck-order-1"]
    assert len(departure.pallets) == counts["truck_pallets"] == first.quantity
    assert sorted(map(_shifted, departure.pallets)) == sorted(f"pallet-{n}" for n in range(1, counts["pallets"] + 1))
    return Compared(chronology, labels, seen)


def expected_kpis(chronology: dict[str, Any]) -> dict[str, float]:
    """Order 1's KPIs (M-02, M-04, M-09) from the chronology: lateness ``max(0, loading_end - 2400)``, yard wait
    ``entry - arrival``, dock stay ``departure - entry`` and its C missions' mean time from confirmation to
    conclusion."""
    at = {(event["event"], event["subject"]): event["time"] for event in chronology["events"]}
    loading_end, deadline = at[("order.completed", "order-1")], 2400.0  # §16.1: order 1's deadline
    arrival, entry = at[("truck.arrived", "truck-order-1")], at[("truck.admitted", "truck-order-1")]
    c_labels = [label for label, derived in chronology["missions"].items() if derived["type"] == "C"]
    c_times = [at[("mission.concluded", label)] - at[("mission.confirmed", label)] for label in c_labels]
    return {
        "arrival": arrival,
        "lateness": max(0.0, loading_end - deadline),
        "yard_wait": entry - arrival,
        "dock_stay": at[("truck.departed", "truck-order-1")] - entry,
        "c_mission_time": math.fsum(c_times) / len(c_times),
    }


def assert_run_kpis(found: Recorded, compared: Compared, expected: dict[str, float]) -> None:
    """Order 1's KPIs computed from the run's events equal `expected` (:func:`expected_kpis`), and both orders of
    ``O_W`` of the run to 3600 (orders 1 and 2, deadlines 2400 and 3000) complete, which the KPIs attached to the run
    count."""
    plant = found.plant
    first = plant.orders()[0]
    assert first.deadline == 2400.0
    order_events = by_order(found)["order-1"]
    c_labels = {label for label, derived in compared.chronology["missions"].items() if derived["type"] == "C"}
    run_c = [found.missions[m] for m, label in compared.labels.items() if label in c_labels]
    run_c_times = [m.concluded_at - m.confirmed_at for m in run_c if m.concluded_at is not None]
    assert len(run_c_times) == len(c_labels)
    assert {
        "lateness": max(0.0, order_events["completed"] - first.deadline),
        "yard_wait": order_events["admitted"] - order_events["arrived"],
        "dock_stay": order_events["departed"] - order_events["admitted"],
        "c_mission_time": math.fsum(run_c_times) / len(run_c_times),
    } == {name: approx(expected[name]) for name in ("lateness", "yard_wait", "dock_stay", "c_mission_time")}
    assert found.collectors is not None
    kpis = plant.env.fingerprint().kpis
    assert (kpis["coordinator/orders_due"], kpis["coordinator/orders_due_completed"]) == (2.0, 2.0)
    assert [order.completed for order in plant.orders()[:2]] == [True, True]


def assert_window_kpis(short: Recorded, expected: dict[str, float]) -> None:
    """The run `short` to :data:`KPI_HORIZON`, in which ``O_W`` is order 1 alone, reaches it with no failure and gives
    ``orders_due`` 1, ``orders_due_completed`` 1, ``lateness_mean``, ``dock_stay_count`` 1 with ``dock_stay_mean``,
    ``c_missions`` 6 with ``c_mission_time_mean`` of `expected`, and the yard waits ended in that window (orders 1 and
    2), each from the run's events."""
    short_env = short.plant.env
    assert short_env.now == short.plant.horizon == KPI_HORIZON and short_env.failure is None
    assert short.steps < STEPS and short.invariants.checked == len(short.events)
    windowed = short_env.fingerprint().kpis
    yard = [v["admitted"] - v["arrived"] for v in by_order(short).values() if "admitted" in v]
    assert len(yard) == 2  # orders 1 and 2: their trucks arrive and enter at 1800 and 2400
    assert {
        name: windowed[f"coordinator/{name}"]
        for name in (
            "orders_due",
            "orders_due_completed",
            "lateness_mean",
            "dock_stay_count",
            "dock_stay_mean",
            "c_missions",
            "c_mission_time_mean",
            "yard_wait_count",
            "yard_wait_mean",
        )
    } == {
        "orders_due": 1.0,
        "orders_due_completed": 1.0,
        "lateness_mean": approx(expected["lateness"]),
        "dock_stay_count": 1.0,
        "dock_stay_mean": approx(expected["dock_stay"]),
        "c_missions": 6.0,
        "c_mission_time_mean": approx(expected["c_mission_time"]),
        "yard_wait_count": 2.0,
        "yard_wait_mean": approx(math.fsum(yard) / len(yard)),
    }


def test_ac55_sr01_order_1_matches_its_chronology() -> None:
    """AC-55 (§16.1, §17; design §10): SR-01's order 1 under the test policies, with W77's aisle rule off, the fixed
    demand of §16.1 and the plant's KPIs attached, run to 3600 with ``PlantInvariants``, against the chronology derived
    by hand (P3-D11), by :func:`compare`.

    - Every one of its 171 events (the order, production, area and truck events; each A, B and C mission's
      confirmation, start, arrival at its origin, pallet on board, arrival at its destination, pallet placed, leaving
      and conclusion; the truck's travel in; the waits; the columns opened and done; the area freed; the departure and
      the completion) happens once, at the derived instant within 1e-9 s; no other event of order 1 under these labels
      happens.
    - The events of one instant come in the fixture's order: the run's sequence of the 171 events equals the fixture's,
      the ``unordered`` pair (648.5: ``pallet-3`` created, B1 at its origin) in either order. The ``assumed_order``
      groups, ordered by the derivation on the assumption that the plant does that work in the holders'
      ``picked_up`` and ``dropped_off`` hooks, are checked first, each apart, so that a difference there is named as
      one (F-21, W50 for the others).
    - The missions carry the derived vehicles, pallets, positions and (A, B) ids, and the counts agree (T-01 to T-07,
      A-13, A-33).
    - KPIs (M-02, M-04, M-09): order 1's lateness ``max(0, loading_end - 2400)``, yard wait ``entry - 1800``, dock stay
      ``departure - entry`` and its six C missions' mean time, computed from the run's events, equal the chronology's;
      both orders of ``O_W`` complete in the run to 3600. A second run of the same set-up to 2400.5 s, in which
      ``O_W`` is order 1 alone, gives ``orders_due`` 1, ``orders_due_completed`` 1, ``lateness_mean``,
      ``dock_stay_count`` 1 with ``dock_stay_mean``, ``c_missions`` 6 with ``c_mission_time_mean`` of the chronology,
      and the yard waits ended in that window (orders 1 and 2), each from the run's events."""
    assert len(json.loads(FIXTURE.read_text(encoding="utf-8"))["events"]) == 171
    found = run_sr01(aisle_rule=False, kpis=True)
    plant, env = found.plant, found.plant.env
    assert env.now == plant.horizon == 3600.0 and env.failure is None
    assert found.steps < STEPS and found.invariants.checked == len(found.events)

    compared = compare(FIXTURE, found)
    # open point 5: the C missions' ids are not derived; the independent review's (from 1) are these, from 0
    assert [m for m, label in compared.labels.items() if label.startswith("C")] == [
        f"mission-{n}" for n in (24, 27, 30, 32, 34, 35)
    ]

    # the KPIs of order 1, from the chronology and from the run's events
    expected = expected_kpis(compared.chronology)
    assert (expected["arrival"], expected["lateness"], expected["yard_wait"]) == (1800.0, 0.0, 0.0)
    assert expected["dock_stay"] == approx(252.3) and expected["c_mission_time"] == approx(42.05)
    assert_run_kpis(found, compared, expected)

    # the run to 2400.5: O_W is order 1 alone
    short = run_sr01(aisle_rule=False, kpis=True, config=sr01_config().replace("run.observation_duration", KPI_HORIZON))
    assert_window_kpis(short, expected)


def by_order(found: Recorded) -> dict[str, dict[str, float]]:
    """The instants of each order's truck and completion, from the run's events: ``arrived`` (``truck.yard_arrived``),
    ``admitted`` (``truck.admitted``), ``departed`` (``truck.departed`` of its truck) and ``completed`` (the
    ``loading_end`` of ``order.completed``)."""
    found_at: dict[str, dict[str, float]] = {}
    truck_of: dict[str, str] = {}
    for e in found.events:
        if isinstance(e, TruckYardArrived):
            found_at.setdefault(e.order, {})["arrived"] = float(e.t)
        elif isinstance(e, TruckAdmitted):
            found_at.setdefault(e.order, {})["admitted"] = float(e.t)
            truck_of[e.truck] = e.order
        elif isinstance(e, TruckDeparted):
            found_at[truck_of[e.truck]]["departed"] = float(e.t)
        elif isinstance(e, OrderCompleted):
            found_at[e.order]["completed"] = float(e.loading_end)
    return found_at
