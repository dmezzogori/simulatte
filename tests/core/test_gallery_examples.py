from __future__ import annotations

import runpy
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _run(name: str) -> str:
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        runpy.run_path(str(EXAMPLES / name), run_name="__main__")
    return buf.getvalue()


def test_gallery_dispatching_stateless_runs() -> None:
    out = _run("gallery_dispatching_stateless.py")
    for rule in ("SPT", "EDD", "ODD", "MODD", "CR", "FCFS", "WINQ"):
        assert rule in out
    assert "tardiness" in out


def test_gallery_dispatching_stateless_rows_differ() -> None:
    # The rows of a comparison must differ: a table of ties would show nothing.
    import importlib.util

    path = EXAMPLES / "gallery_dispatching_stateless.py"
    spec = importlib.util.spec_from_file_location("gds", path)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    spt = mod.run(mod.RULES["SPT"])
    fcfs = mod.run(mod.RULES["FCFS"])
    assert spt["makespan"] != fcfs["makespan"], "SPT and FCFS have the same makespan: the rule is not applied"
    # ODD and MODD differ only once an operation is past its due date, so their KPIs differ only when the due
    # dates are tight enough to make jobs late.
    odd = mod.run(mod.RULES["ODD"])
    modd = mod.run(mod.RULES["MODD"])
    assert odd != modd, "ODD and MODD have the same KPIs: the due dates are not tight"


def test_gallery_dispatching_parameterized_runs() -> None:
    out = _run("gallery_dispatching_parameterized.py")
    for rule in ("PST", "S/RO", "ATC", "COVERT", "Raghu"):
        assert rule in out
    assert "tardiness" in out


def test_gallery_dispatching_focus_runs() -> None:
    out = _run("gallery_dispatching_focus.py")
    for name in ("first come first served", "default weights", "mostly SPT", "equal weights"):
        assert name in out
    assert "tardiness" in out


def test_gallery_benchmark_shops_runs() -> None:
    out = _run("gallery_benchmark_shops.py")
    for name in ("pure job shop", "general flow shop", "pure flow shop"):
        assert name in out
    assert "tardiness" in out


def test_gallery_release_workload_runs() -> None:
    out = _run("gallery_release_workload.py")
    for name in ("immediate", "LUMS COR", "SLAR", "SLAR-Limit", "continuous"):
        assert name in out
    assert "tardiness" in out


def test_gallery_release_wip_runs() -> None:
    out = _run("gallery_release_wip.py")
    for name in ("ConWIP", "DRACO"):
        assert name in out
    assert "tardiness" in out


def test_gallery_release_triggers_runs() -> None:
    out = _run("gallery_release_triggers.py")
    for name in ("immediate", "starvation", "periodic"):
        assert name in out


def test_all_gallery_scripts_are_listed() -> None:
    # Every gallery script has a test above.
    scripts = sorted(p.name for p in EXAMPLES.glob("gallery_*.py"))
    assert scripts == [
        "gallery_benchmark_shops.py",
        "gallery_dispatching_focus.py",
        "gallery_dispatching_parameterized.py",
        "gallery_dispatching_stateless.py",
        "gallery_release_triggers.py",
        "gallery_release_wip.py",
        "gallery_release_workload.py",
    ]
