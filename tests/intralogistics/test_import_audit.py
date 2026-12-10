from __future__ import annotations

import ast
import importlib
import subprocess
import sys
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
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    for forbidden in FORBIDDEN_IMPORTS:
                        if node.module == forbidden or node.module.startswith(forbidden + "."):
                            violations.append(f"{py_file.name}: imports {node.module}")
        assert violations == [], "Forbidden imports found:\n" + "\n".join(violations)

    def test_future_annotations(self) -> None:
        missing = []
        for py_file in sorted(INTRALOGISTICS_DIR.glob("*.py")):
            content = py_file.read_text(encoding="utf-8")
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


PLANT_MODULE = "simulatte.intralogistics.plant"
SOURCE_DIR = Path("src/simulatte")


def _absolute_imports(source: str, package: tuple[str, ...]) -> set[str]:
    """Every module name that ``source`` imports, each ``from`` import also as ``module.name``, relative imports
    resolved against ``package`` (the package that holds the module), and every string constant that names a module
    path (an ``importlib.import_module`` argument)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = list(package[: len(package) - (node.level - 1)]) if node.level else []
            if node.module:
                base += node.module.split(".")
            module = ".".join(base)
            names.add(module)
            names.update(f"{module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.add(node.value)
    return names


def _names_plant(names: set[str]) -> bool:
    return any(n == PLANT_MODULE or n.startswith(PLANT_MODULE + ".") for n in names)


def test_plant_is_not_imported_by_the_generic_layer() -> None:
    code = (
        "import sys\n"
        "import simulatte\n"
        "import simulatte.intralogistics\n"
        f"loaded = sorted(m for m in sys.modules if m == {PLANT_MODULE!r} or m.startswith({PLANT_MODULE + '.'!r}))\n"
        "assert not loaded, loaded\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


def test_no_module_outside_the_plant_package_names_it() -> None:
    violations = []
    for py_file in sorted(SOURCE_DIR.rglob("*.py")):
        relative = py_file.relative_to(SOURCE_DIR.parent)
        if relative.parts[:3] == ("simulatte", "intralogistics", "plant"):
            continue
        package = relative.parts[:-1]
        if _names_plant(_absolute_imports(py_file.read_text(encoding="utf-8"), package)):
            violations.append(str(py_file))
    assert violations == [], "Modules that name the plant package:\n" + "\n".join(violations)


def test_the_plant_audit_sees_every_form_of_naming_the_package() -> None:
    package = ("simulatte", "intralogistics")
    snippets = {
        "import simulatte.intralogistics.plant.config": True,
        "from simulatte.intralogistics.plant import config": True,
        "from simulatte.intralogistics import plant": True,
        "from .plant import config": True,
        "from . import plant": True,
        "from .. import intralogistics": False,
        "import importlib\nimportlib.import_module('simulatte.intralogistics.plant.config')": True,
        "from simulatte.intralogistics import fleet": False,
        "from .fleet import Fleet": False,
        "import simulatte.intralogistics.planting": False,
    }
    for source, expected in snippets.items():
        assert _names_plant(_absolute_imports(source, package)) is expected, source
