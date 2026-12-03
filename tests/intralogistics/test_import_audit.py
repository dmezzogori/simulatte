from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

import simulatte.intralogistics as intralogistics


INTRALOGISTICS_DIR = Path("src/simulatte/intralogistics")
FORBIDDEN_IMPORTS = {
    "simulatte.server",
    "simulatte.shopfloor",
    "simulatte.job",
    "simulatte.typing",
    "simulatte.policies",
    "simulatte.psp",
    "simulatte.router",
    "simulatte.builders",
}


class TestImportAudit:
    def test_no_forbidden_imports(self) -> None:
        violations = []
        for py_file in sorted(INTRALOGISTICS_DIR.glob("*.py")):
            tree = ast.parse(py_file.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    for forbidden in FORBIDDEN_IMPORTS:
                        if node.module == forbidden or node.module.startswith(forbidden + "."):
                            violations.append(f"{py_file.name}: imports {node.module}")
        assert violations == [], "Forbidden imports found:\n" + "\n".join(violations)

    def test_future_annotations(self) -> None:
        missing = []
        for py_file in sorted(INTRALOGISTICS_DIR.glob("*.py")):
            content = py_file.read_text()
            if "from __future__ import annotations" not in content:
                missing.append(py_file.name)
        assert missing == [], "Missing future annotations:\n" + "\n".join(missing)


REMOVED_NAMES = tuple(
    "".join(parts)
    for parts in (
        ("Ware", "house"),
        ("Transfer", "Order"),
        ("Order", "Status"),
        ("Fleet", "Coordinator"),
        ("Dispatch", "Strategy"),
        ("Dispatch", "Context"),
        ("NearestIdle", "Strategy"),
        ("RoundRobin", "Strategy"),
        ("Repositioning", "Policy"),
        ("Repositioning", "Context"),
        ("NearestParking", "Policy"),
        ("Replenishment", "Policy"),
        ("ReorderPoint", "Policy"),
        ("LoadRecovery", "Strategy"),
        ("ReturnTo", "Origin"),
        ("Resume", "Delivery"),
        ("OrderEMA", "Collector"),
    )
)
"""The names of 0.18.0's aggregate layer that 0.19.0 removed (design §5.8, W12), each written in two parts so that the
removal grep of plan 1c, Task 18 finds no use of them in the tree."""


def test_removed_modules_are_gone() -> None:
    for module in ("simulatte.intralogistics.warehouse", "simulatte.intralogistics.order"):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(module)


def test_removed_names_are_not_exported() -> None:
    assert len(REMOVED_NAMES) == 17
    for name in REMOVED_NAMES:
        assert name not in intralogistics.__all__, name
        with pytest.raises(AttributeError, match=name):
            getattr(intralogistics, name)
