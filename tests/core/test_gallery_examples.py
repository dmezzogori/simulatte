from __future__ import annotations

from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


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
