from __future__ import annotations

import inspect
import re
import runpy
from pathlib import Path

import pytest

from simulatte.environment import Environment
from simulatte.trace import Trace, TraceRecorder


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


def test_the_example_writes_out_the_small_reference_plant() -> None:
    """The example's ``sr01()``, which its page shows in full, and the library's ``sr01_config()`` are one
    configuration with their defaults filled, the pallet and rack sizes included, which the example leaves to the
    defaults."""
    from simulatte.intralogistics.plant import sr01_config

    root = Path(__file__).resolve().parents[2]
    example = runpy.run_path(str(root / "examples" / "plant_warehouse.py"), run_name="__headless__")["sr01"]()
    forms = [config.with_defaults().to_dict() for config in (sr01_config(), example)]
    for form in forms:
        form.pop("origins")
    assert forms[0] == forms[1]


def test_plant_reference_example_runs(capsys) -> None:
    """The lines that do not depend on the draws: the example's orders, and the numbers computed from them, are
    measured equal across CPython 3.12 to 3.15 and PyPy 3.12 on one platform and not guaranteed across platforms,
    and CI runs five interpreters."""
    example = Path(__file__).resolve().parents[2] / "examples" / "plant_reference.py"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    assert "The small reference plant with the built-in demand generator" in output
    assert "Registry: 18 policies in 9 slots" in output
    assert "Profiles: 4 constructed in " in output
    assert "Calibration: simplified mode, target mono-SKU share 0.450, expected 0.450" in output
    assert "Expected class shares: A 0.500, B 0.300, C 0.200" in output
    assert "Sizer: the counts it computes equal the given ones: True" in output
    assert "Without a rest policy: PreflightError, nothing was built" in output
    assert "Demand, expected against observed over 2000 orders drawn alone:" in output
    assert "  orders of one SKU: 0.450 against " in output
    assert "Demand trace: " in output
    assert "Failures: none" in output


def test_plant_mini_example_runs_with_the_reference_set_and_writes_its_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The lines that do not depend on the draws; the example runs in a directory of its own, writes its trace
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
    assert "The small reference plant, retrieval by FifoPallet and by LowestLevelPallet, one demand" in output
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
    browser; the copies must stay equal, and the plant is the one of the plant tests' determinism runs."""
    from tests.intralogistics.plant.named import REFERENCE_SET
    from tests.intralogistics.plant.test_generator import automatic_profiles_config

    root = Path(__file__).resolve().parents[2] / "examples"
    reference = runpy.run_path(str(root / "plant_reference.py"), run_name="__headless__")
    user = runpy.run_path(str(root / "plant_user_policy.py"), run_name="__headless__")
    forms = [config.with_defaults().to_dict() for config in (reference["reference_plant"](), user["reference_plant"]())]
    assert forms[0] == forms[1]
    assert reference["REFERENCE_SET"] == user["REFERENCE_SET"] == dict(REFERENCE_SET)
    expected = automatic_profiles_config().with_defaults().to_dict()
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
