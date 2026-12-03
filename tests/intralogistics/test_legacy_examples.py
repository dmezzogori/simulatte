"""Tests of the 0.18.0 intralogistics examples, on warehouses and transfer orders, kept while the old layer exists (plan
1c, Task 16; acceptance record, Task 16): ``FleetCoordinator``, ``Warehouse``, ``ReorderPointPolicy``, the load
recovery and the hooks were exercised by the examples, and no migrated test covers their lines, so that the suite keeps
its coverage floor until Task 18 deletes this module with them. The examples are the copies of
``tests/fixtures/traces/legacy_examples`` (their 0.18.0 collectors removed, which take a ``Fleet`` now; the map frames
are recorded from them too). The three tests are those of ``test_examples.py`` at the base of Task 16, verbatim but for
the directory of the examples (``LEGACY``), and the test of ``test_traffic_scenarios.py`` that runs them under a
``ReservationController`` with its helpers, verbatim but for that directory, and the advanced variant of
``test_resource_events.py::test_replay_equals_live_full_registry_fleet_example`` with its scenario (the other variant,
``congested``, is on the fleet layer and stays there)."""

from __future__ import annotations

import contextlib
import re
import runpy
from collections.abc import Iterator
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pytest

import simulatte.intralogistics as intralogistics
import simulatte.intralogistics.builders as builders
from simulatte.environment import Environment
from simulatte.intralogistics import AGVType, FleetCoordinator, ReservationController
from simulatte.intralogistics.events import TrafficDeadlock, TrafficReserved, TrafficWaitEnded, TrafficWaitStuck
from tests.intralogistics.traffic_support import FullReplay, TrafficInvariants

LEGACY = Path(__file__).resolve().parents[1] / "fixtures" / "traces" / "legacy_examples"


def test_intralogistics_simple_example_runs(capsys) -> None:
    example = LEGACY / "intralogistics_simple.py"

    runpy.run_path(str(example), run_name="__main__")

    captured = capsys.readouterr()
    assert "Simple intralogistics example" in captured.out
    assert "Layout nodes: 5" in captured.out
    assert "AGVs: 2" in captured.out
    assert "Completed orders: 4/4" in captured.out
    assert "WH-A inventory: 100 -> 69" in captured.out
    assert "WH-B inventory: 0 -> 31" in captured.out


def test_intralogistics_intermediate_example_runs(monkeypatch, capsys) -> None:
    plotting = find_spec("matplotlib") is not None
    if plotting:
        import matplotlib.pyplot

    if plotting:
        monkeypatch.setattr(matplotlib.pyplot, "show", lambda: None)

    example = LEGACY / "intralogistics_intermediate.py"
    example_globals = runpy.run_path(str(example), run_name="__main__" if plotting else "__headless__")
    if not plotting:
        example_globals["main"](plot=False)

    captured = capsys.readouterr()
    assert "Manufacturing Plant Floor" in captured.out
    assert "10 nodes" in captured.out
    assert "3 AGVs" in captured.out
    assert "8 submitted" in captured.out
    assert "8 completed" in captured.out
    assert "0 failed" in captured.out
    assert "Fleet report:" in captured.out
    assert "Warehouse inventory:" in captured.out
    assert "Steel Sheets" in captured.out
    assert "Plastic Pellets" in captured.out
    assert "Electronics" in captured.out


def test_intralogistics_advanced_example_runs(monkeypatch, capsys) -> None:
    plotting = find_spec("matplotlib") is not None
    if plotting:
        import matplotlib.pyplot

    if plotting:
        monkeypatch.setattr(matplotlib.pyplot, "show", lambda: None)

    example = LEGACY / "intralogistics_advanced.py"
    example_globals = runpy.run_path(str(example), run_name="__main__" if plotting else "__headless__")
    if not plotting:
        example_globals["main"](plot=False)

    captured = capsys.readouterr()
    assert "Multi-Warehouse Distribution Hub" in captured.out
    assert "16 nodes" in captured.out
    assert "5 AGVs" in captured.out
    assert "Shift summary:" in captured.out
    assert "0 failed" in captured.out
    assert "replenishment)" in captured.out
    assert "Outbound:" in captured.out
    assert "Replenishment:" in captured.out
    # The 8-hour shift must still exhibit at least one replenishment (a late-shift,
    # time-triggered event). Guard against a future horizon change silently dropping it.
    repl = re.search(r"Replenishment:\s+(\d+) completed", captured.out)
    assert repl is not None and int(repl.group(1)) >= 1, "expected >=1 replenishment"
    # Charging is surfaced per-AGV in the fleet report as "charging=<pct>". The field is
    # printed for every AGV unconditionally, so assert at least one AGV has a non-zero
    # charging percentage to actually guard the documented charging behavior.
    charging_pcts = re.findall(r"charging=([\d.]+)%", captured.out)
    assert charging_pcts and any(float(p) > 0 for p in charging_pcts), "expected >=1 AGV to have charged"
    assert "Warehouse inventory" in captured.out
    assert "Receiving:" in captured.out
    assert "Bulk Storage:" in captured.out
    assert "Dispatch:" in captured.out
    assert "Fleet report:" in captured.out
    assert "Fleet utilization:" in captured.out
    assert "EMA metrics:" in captured.out
    assert "Fulfillment time:" in captured.out


@contextlib.contextmanager
def under_reservation() -> Iterator[list[tuple[FullReplay, TrafficInvariants]]]:
    """Run the examples of ``examples/`` with every coordinator on its own ``ReservationController`` (vehicle length 0)
    with a full replay and the invariants attached; yields the pairs, one per coordinator."""
    pairs: list[tuple[FullReplay, TrafficInvariants]] = []

    class Reserved(FleetCoordinator):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            controller = ReservationController(env=kwargs["env"], graph=kwargs["graph"])
            super().__init__(*args, **{**kwargs, "traffic_controller": controller})
            pairs.append((FullReplay(self.env, from_snapshot=True), TrafficInvariants(self.env, controller)))

    def with_length(*args: Any, **kwargs: Any) -> AGVType:
        if kwargs.get("length") is None:
            kwargs["length"] = 0.0
        return AGVType(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        for module in (intralogistics, builders):
            patch.setattr(module, "FleetCoordinator", Reserved)
            patch.setattr(module, "AGVType", with_length)
        yield pairs


def run_example(name: str, capsys: pytest.CaptureFixture[str]) -> str:
    """Run the example `name` headless and return what it printed."""
    namespace = runpy.run_path(str(LEGACY / f"{name}.py"), run_name="__headless__")
    namespace["main"](**({} if name == "intralogistics_simple" else {"plot": False}))
    return capsys.readouterr().out


COMPLETED = {
    "intralogistics_intermediate": r"Orders: \d+ submitted, (\d+) completed",
    "intralogistics_advanced": r"Outbound: +(\d+) completed",
}
"""How each example prints its completed orders (the outbound ones for the advanced example)."""


@pytest.mark.parametrize("name", ["intralogistics_simple", "intralogistics_intermediate", "intralogistics_advanced"])
def test_the_examples_hold_the_traffic_invariants_under_a_reservation_controller(
    name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """spec §17: the invariants and the replay hold; no deadlock is left unresolved and no stuck wait is still open at
    the end; the intermediate and advanced examples complete as many orders as under free flow."""
    with under_reservation() as pairs:
        reserved = run_example(name, capsys)
    assert len(pairs) == 1
    replay, invariants = pairs[0]
    assert replay.events and invariants.checked > 0
    assert replay.of(TrafficReserved)
    assert not [e for e in replay.of(TrafficDeadlock) if e.action == "unresolved"]
    events = replay.events
    for index, stuck in enumerate(events):
        if isinstance(stuck, TrafficWaitStuck):
            assert any(isinstance(e, TrafficWaitEnded) and e.agv == stuck.agv for e in events[index:]), stuck
    if name in COMPLETED:
        free = run_example(name, capsys)  # the same example under free flow
        counts = []
        for text in (reserved, free):
            match = re.search(COMPLETED[name], text)
            assert match is not None, text
            counts.append(int(match.group(1)))
        assert counts[0] == counts[1] > 0


def _run_advanced_example(monkeypatch: pytest.MonkeyPatch) -> FullReplay:
    """Run ``examples/intralogistics_advanced.py`` unchanged, with its environment in debug mode and replayed."""
    plotting = find_spec("matplotlib") is not None
    if plotting:
        import matplotlib.pyplot

    import simulatte.environment

    replays: list[FullReplay] = []

    class Checked(Environment):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, debug=True, **kwargs)
            replays.append(FullReplay(self))

    if plotting:
        monkeypatch.setattr(matplotlib.pyplot, "show", lambda: None)
    monkeypatch.setattr(simulatte.environment, "Environment", Checked)
    example_globals = runpy.run_path(
        str(LEGACY / "intralogistics_advanced.py"), run_name="__main__" if plotting else "__headless__"
    )
    if not plotting:
        example_globals["main"](plot=False)
    (replay,) = replays
    return replay


def test_replay_equals_live_full_registry_fleet_example(monkeypatch: pytest.MonkeyPatch) -> None:
    replay = _run_advanced_example(monkeypatch)  # FullReplay asserted every entity of every kind after every event

    types = {event.type_name for event in replay.events}
    expected = {"charging.started", "charging.ended", "agv.battery_changed", "agv.move_ended"}
    expected |= {"warehouse.inventory_changed", "warehouse.slot_changed", "order.status_changed"}
    assert expected <= types, expected - types
    assert replay.seeded is not None and replay.seeded == replay.state
    assert len(replay.events) > 1000
