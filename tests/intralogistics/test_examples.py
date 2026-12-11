from __future__ import annotations

import inspect
import re
import runpy
from importlib.util import find_spec
from pathlib import Path

import pytest

from simulatte.environment import Environment
from simulatte.trace import Trace, TraceRecorder


def test_intralogistics_simple_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_simple.py"

    runpy.run_path(str(example), run_name="__main__")

    captured = capsys.readouterr()
    assert "Simple intralogistics example" in captured.out
    assert "Layout nodes: 5" in captured.out
    assert "AGVs: 2" in captured.out
    assert "Completed transfers: 4/4" in captured.out
    assert "WH-A pallets of A: 50 (a source refills each position)" in captured.out
    assert "WH-B pallets received: 4 (a sink removes each pallet)" in captured.out


def test_intralogistics_intermediate_example_runs(monkeypatch, capsys) -> None:
    plotting = find_spec("matplotlib") is not None
    if plotting:
        import matplotlib.pyplot

    if plotting:
        monkeypatch.setattr(matplotlib.pyplot, "show", lambda: None)

    example = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_intermediate.py"
    example_globals = runpy.run_path(str(example), run_name="__main__" if plotting else "__headless__")
    if not plotting:
        example_globals["main"](plot=False)

    captured = capsys.readouterr()
    assert "Manufacturing Plant Floor" in captured.out
    assert "10 nodes" in captured.out
    assert "3 AGVs" in captured.out
    assert "8 submitted" in captured.out
    assert "8 completed" in captured.out
    assert "0 open" in captured.out
    assert "Fleet report:" in captured.out
    assert "Buffer stock:" in captured.out
    assert "Steel Sheets           RM:  20 ->  17  FG:   0 ->   3" in captured.out
    assert "Steel Sheets" in captured.out
    assert "Plastic Pellets" in captured.out
    assert "Electronics" in captured.out


def test_intralogistics_advanced_example_runs(monkeypatch, capsys) -> None:
    plotting = find_spec("matplotlib") is not None
    if plotting:
        import matplotlib.pyplot

    if plotting:
        monkeypatch.setattr(matplotlib.pyplot, "show", lambda: None)

    example = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_advanced.py"
    example_globals = runpy.run_path(str(example), run_name="__main__" if plotting else "__headless__")
    if not plotting:
        example_globals["main"](plot=False)

    captured = capsys.readouterr()
    assert "Multi-Buffer Distribution Hub" in captured.out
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
    assert "Buffer stock" in captured.out
    assert "Receiving:" in captured.out
    assert "Bulk Storage:" in captured.out
    assert "Dispatch:" in captured.out
    assert "Fleet report:" in captured.out
    assert "Fleet utilization:" in captured.out
    assert "Fleet KPIs:" in captured.out
    assert "Mission time:" in captured.out


def test_intralogistics_traffic_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_traffic.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "Layout: 13 nodes; fleet: 3 AGVs" in output
    assert "Completed orders: 12/12 at t = 907.1 s" in output
    assert "Blocked time:   260.9 s over 20 waits" in output
    assert "Deadlocks:      4 resolved, 0 unresolved" in output
    assert "Stuck waits:    0" in output
    assert "Reroutes:       0" in output
    assert "Make-way moves: 0" in output
    for agv in ("AGV-1", "AGV-2", "AGV-3"):
        assert f"{agv}: state=IDLE, node=S" in output


def test_intralogistics_components_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_components.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "Layout: 54 nodes; fleets: A, B, C of 2 vehicles each; horizon 3600 s" in output
    assert "Pallets created: 61" in output
    assert "Pallets stored:  60" in output
    assert "Pallets staged:  36" in output
    assert "Pallets loaded:  30" in output
    assert "Trucks departed: 5" in output
    assert "Failures:        none" in output
    assert "Rack:    24 of 24 slots occupied" in output
    assert "Staging: 6 of 12 positions occupied" in output
    assert "Dock:    empty" in output


def test_plant_warehouse_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "plant_warehouse.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "SR-01 plant warehouse" in output
    assert "Sizer: the counts it computes equal the given ones: True; k_reference 484 s" in output
    assert (
        "Nominal utilisation: lines 0.19, A 0.31, B 0.45, C 0.51, docks 0.49, staging 1.25, "
        "staging_from_retrieval 0.47, aisles 0.55"
    ) in output
    assert "Horizon 3600 s; orders issued 5, completed 3" in output
    assert "Order 1: loading end 2052.3 s, deadline 2400.0 s" in output
    assert "Lateness of order 1: 0.0 s" in output
    assert "A missions: 30 concluded, mean 27.7 s from confirmation" in output
    assert "B missions: 30 concluded, mean 61.5 s from confirmation" in output
    assert "C missions: 18 concluded, mean 42.1 s from confirmation" in output
    assert "Demand trace: 5 orders, sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c" in output
    assert "Failures: none" in output


def test_plant_warehouse_example_reports_a_failed_run(capsys) -> None:
    """The example's failure path: a missions slot that confirms and revokes an A mission for ever stalls the round at
    605 s; the example prints the kind and the time, stops there and reports order 1 as not complete."""
    from tests.intralogistics.plant.policies import ConfirmThenRevoke

    example = Path(__file__).resolve().parents[2] / "examples" / "plant_warehouse.py"
    main = runpy.run_path(str(example), run_name="__headless__")["main"]
    stock = main.__globals__["controller"]

    def stalling(config):
        controller = stock(config)
        controller.missions_ab = ConfirmThenRevoke(forever=True)
        return controller

    main.__globals__["controller"] = stalling
    main()
    output = capsys.readouterr().out
    assert "Stopped 605 s; orders issued" in output
    assert "Order 1: not complete" in output
    assert "Failures: stalled at t = 605.0 s" in output


def test_the_plant_guide_builds_the_configuration_of_the_example() -> None:
    """The guide's SR-01 dictionary (its first run block) and the example's ``sr01()`` are one configuration with its
    defaults filled: they differ only in what the example states and the guide leaves to the defaults (the custom
    composer, which a demand trace does not read, and ``replication_count``)."""
    root = Path(__file__).resolve().parents[2]
    guide = (root / "docs" / "guides" / "plant.md").read_text(encoding="utf-8")
    block = re.search(r"```python \{ \.run \}\n(.*?)\n```", guide, re.DOTALL)
    assert block is not None
    namespace: dict = {"__name__": "__main__"}
    exec(compile(block.group(1), "plant.md:block-1", "exec"), namespace)
    example = runpy.run_path(str(root / "examples" / "plant_warehouse.py"), run_name="__headless__")["sr01"]()
    forms = [config.with_defaults().to_dict() for config in (namespace["config"], example)]
    for form in forms:
        form.pop("origins")
        form["demand"].pop("composition", None)
        form["run"].pop("replication_count")
    assert forms[0] == forms[1]


def test_plant_reference_example_runs(capsys) -> None:
    """The lines that do not depend on the draws (W53): the example's orders, and the numbers computed from them, are
    measured equal across CPython 3.12 to 3.15 and PyPy 3.12 on one platform and not guaranteed across platforms
    (W91), and CI runs five interpreters."""
    example = Path(__file__).resolve().parents[2] / "examples" / "plant_reference.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "SR-01 with the built-in demand generator" in output
    assert "Registry: 18 policies in 9 slots" in output
    assert "Profiles: 4 constructed in " in output
    assert "Calibration: simplified mode, target mono-SKU share 0.450, expected 0.450" in output
    assert "Expected class shares: A 0.500, B 0.300, C 0.200" in output
    assert "Sizer: the counts it computes equal SR-01's: True" in output
    assert (
        "Without a rest policy: build_plant: the controller leaves the required slots empty: rest (F-20); "
        "nothing was built" in output
    )
    assert "Demand, expected against observed over 2000 orders drawn alone:" in output
    assert "  orders of one SKU: 0.450 against " in output
    assert "Demand trace: " in output
    assert "Failures: none" in output


def test_plant_mini_example_runs_with_the_reference_set_and_writes_its_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The lines that do not depend on the draws (W91); the example runs in a directory of its own, writes its trace
    there and names the reference set's policies."""
    from tests.intralogistics.plant.named import REFERENCE_SET

    example = Path(__file__).resolve().parents[2] / "examples" / "plant_mini.py"
    monkeypatch.chdir(tmp_path)
    scope = runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out.splitlines()
    assert re.fullmatch(r"t = 10800 s; \d+ orders issued, \d+ completed", output[0])
    assert re.fullmatch(r"orders_due_completed \d+ of \d+ due in the window, orders_completed \d+", output[1])
    assert output[2].startswith("late share ")
    assert [line.split(":")[0] for line in output[3:]] == ["fleet A", "fleet B", "fleet C"]
    controller = scope["controller"]
    for slot, name in REFERENCE_SET.items():
        assert type(getattr(controller, slot)).__name__ == name, slot
    trace = Trace.open(tmp_path / "plant_mini.simtrace")
    trace.check()
    assert trace.verify()


def test_plant_user_policy_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "plant_user_policy.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "SR-01, retrieval by FifoPallet and by LowestLevelPallet, one demand" in output
    assert "First run, FifoPallet, built-in demand: " in output
    assert "Second run, LowestLevelPallet, the trace replayed: " in output
    assert output.count("failures: none") == 2
    assert "The two traces are equal: True" in output
    hashes = re.findall(r"Trace hash, (?:first|second) run: +(sha256:[0-9a-f]{64})", output)
    assert len(hashes) == 2 and hashes[0] == hashes[1]
    assert "KPI over the window" in output
    assert "orders completed" in output


def test_the_two_plant_examples_share_one_plant_and_one_set_of_policies() -> None:
    """``plant_user_policy.py`` repeats the configuration of ``plant_reference.py`` so that each runs alone and in the
    browser; the copies must stay equal, and the plant is AC-31's, the fourth determinism run of the plant's tests."""
    from tests.intralogistics.plant.named import REFERENCE_SET
    from tests.intralogistics.plant.test_generator import ac31_config

    root = Path(__file__).resolve().parents[2] / "examples"
    reference = runpy.run_path(str(root / "plant_reference.py"), run_name="__headless__")
    user = runpy.run_path(str(root / "plant_user_policy.py"), run_name="__headless__")
    forms = [config.with_defaults().to_dict() for config in (reference["reference_plant"](), user["reference_plant"]())]
    assert forms[0] == forms[1]
    assert reference["REFERENCE_SET"] == user["REFERENCE_SET"] == dict(REFERENCE_SET)
    expected = ac31_config().with_defaults().to_dict()
    for form in (*forms, expected):
        form.pop("origins")
    assert forms[0] == expected


def test_layout_intralogistics_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "layout_intralogistics.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "Prepared at time: 0" in output
    assert "Layout nodes: 5" in output
    assert "AGVs: vehicle-0, vehicle-1" in output
    assert "Completed transfers: 4/4" in output
    assert "WH-A pallets: 100" in output
    assert "WH-B pallets: 0" in output
    assert "Mission time:" in output


def test_layout_stages_example_runs(capsys) -> None:
    example = Path(__file__).resolve().parents[2] / "examples" / "layout_stages.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "File width: 12 m; machines: 4; orphan placements: 0" in output
    assert "File width: 6 m; machines: 2; orphan placements: 2" in output
    assert "First machine position after machines stage: (1.5, 0.0, 0.0)" in output
    assert "Preserved orphan ids: machine-02, machine-03" in output


@pytest.mark.parametrize(
    "name",
    [
        "intralogistics_simple",
        "intralogistics_intermediate",
        "intralogistics_advanced",
        "intralogistics_traffic",
        "intralogistics_components",
        "plant_warehouse",
        "building_an_agv_system",
    ],
)
def test_each_transport_example_records_a_resolved_layout_with_arcs(name: str, tmp_path: Path) -> None:
    trace_path = tmp_path / f"{name}.simtrace"

    class Recording(Environment):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            TraceRecorder(self, trace_path)

    example = Path(__file__).resolve().parents[2] / "examples" / f"{name}.py"
    main = runpy.run_path(str(example), run_name="__headless__")["main"]
    # run_path returns a copy of the globals; the function holds the module's own
    main.__globals__["Environment"] = Recording
    main(**({"plot": False} if "plot" in inspect.signature(main).parameters else {}))

    layout = Trace.open(trace_path).layout
    assert layout is not None
    assert len(layout["network"]["graph"]["arcs"]) > 0
