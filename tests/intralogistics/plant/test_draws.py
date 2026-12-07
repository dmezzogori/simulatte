"""Draws of the distribution forms and the draw rules of plan 4 (companion X-20, R-02, D-04; P4-D1, P4-D2; Task 51).

The ``ast`` check at the top lists the modules of plan 4 that draw; each task that creates one of them adds its file
name to ``DRAW_MODULES`` (Task 52 ``profiles.py``, Task 53 ``construction.py``, Task 54 ``generator.py``, Task 55
``reference.py``). A name in the list whose file does not exist yet is skipped, so a task may add its name before it
writes the module; ``test_the_draw_modules_that_exist`` pins which of them exist.
"""

from __future__ import annotations

import ast
import math
import random
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import simulatte.intralogistics.plant as plant_package
from simulatte.intralogistics.plant import Dist
from simulatte.intralogistics.plant.draws import index, sampler

PLANT_DIR = Path(plant_package.__file__).parent

# The modules of plan 4 whose draws the rules below constrain (P4-D1). Each task adds its module here.
DRAW_MODULES = ("draws.py", "profiles.py", "construction.py", "generator.py")

# The only module that may construct a ``random.Random`` (D-44's stream).
CONSTRUCTION_MODULE = "construction.py"


def rule_violations(source: str, module: str) -> list[str]:
    """The draw rules of P4-D1 that the source of ``module`` breaks, as short messages: the built-in ``sum`` called
    (every sum of floats is ``math.fsum``, W53), a call of a function of the ``random`` module, a ``random.Random``
    constructed outside ``construction.py``, a name imported from ``random`` other than the class used in
    annotations, and any access to ``env.rng``."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "sum":
                found.append(f"line {node.lineno}: call of the built-in sum")
            if isinstance(func, ast.Name) and func.id == "Random" and module != CONSTRUCTION_MODULE:
                found.append(f"line {node.lineno}: Random( outside {CONSTRUCTION_MODULE}")
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "random":
                if func.attr == "Random":
                    if module != CONSTRUCTION_MODULE:
                        found.append(f"line {node.lineno}: random.Random( outside {CONSTRUCTION_MODULE}")
                else:
                    found.append(f"line {node.lineno}: module-level random.{func.attr}")
        if isinstance(node, ast.ImportFrom) and node.module == "random":
            for alias in node.names:
                if alias.name != "Random":
                    found.append(f"line {node.lineno}: from random import {alias.name}")
        if isinstance(node, ast.Attribute) and node.attr == "rng":
            owner = ast.unparse(node.value)
            if owner == "env" or owner.endswith(".env"):
                found.append(f"line {node.lineno}: {owner}.rng")
    return found


def test_no_builtin_sum_of_floats() -> None:
    """P4-D1, W53: the modules of plan 4 call no built-in ``sum``, no function of the ``random`` module and no
    ``env.rng``, and construct a ``random.Random`` in ``construction.py`` only.

    The reason for ``math.fsum``: ``sum([1.0, 1e100, 1.0, -1e100])`` is 2.0 on CPython 3.12 and later,
    which compensates, and 0.0 where the sum is plain left to right, as on PyPy 3.12;
    ``math.fsum`` is exactly 2.0 on both."""
    assert math.fsum([1.0, 1e100, 1.0, -1e100]) == 2.0
    checked = 0
    for name in DRAW_MODULES:
        path = PLANT_DIR / name
        if not path.exists():
            continue
        checked += 1
        assert rule_violations(path.read_text(), name) == [], name
    assert checked >= 1


def test_the_draw_modules_that_exist() -> None:
    """``draws.py``, ``profiles.py``, ``construction.py`` and ``generator.py`` are checked; no other module of the
    plant package constructs a ``random.Random`` than ``construction.py`` (checked on the whole package, so that a
    module a task forgot to list is still seen)."""
    existing = ("draws.py", "profiles.py", "construction.py", "generator.py")
    assert all(name in DRAW_MODULES for name in existing)
    assert all((PLANT_DIR / name).exists() for name in existing)
    for path in sorted(PLANT_DIR.glob("*.py")):
        if path.name == CONSTRUCTION_MODULE:
            continue
        calls = [
            node
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "Random"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "random"
        ]
        assert calls == [], path.name


@pytest.mark.parametrize(
    ("source", "module", "expected"),
    [
        ("x = sum([1.0, 2.0])", "draws.py", "call of the built-in sum"),
        ("import random\nx = random.random()", "draws.py", "module-level random.random"),
        ("import random\nx = random.Random(1)", "draws.py", "outside construction.py"),
        ("from random import Random\nx = Random(1)", "generator.py", "Random( outside construction.py"),
        ("from random import choice", "reference.py", "from random import choice"),
        ("def f(env):\n    return env.rng('a')", "generator.py", "env.rng"),
        ("def f(self):\n    return self.env.rng", "generator.py", "self.env.rng"),
    ],
)
def test_the_check_finds_what_it_forbids(source: str, module: str, expected: str) -> None:
    assert any(expected in message for message in rule_violations(source, module))


def test_the_check_allows_what_it_permits() -> None:
    allowed = (
        "import math\nimport random\n"
        "def f(rng: random.Random, values: list[float]) -> float:\n"
        "    return math.fsum(values) + rng.random() + rng.expovariate(2.0)\n"
    )
    assert rule_violations(allowed, "draws.py") == []
    assert rule_violations("import random\nrng = random.Random(7)", "construction.py") == []


# --- the draws -------------------------------------------------------------------------------------------------------


class Scripted(random.Random):
    """A stream whose ``random()`` returns the scripted values in turn."""

    def __init__(self, *values: float) -> None:
        super().__init__(0)
        self.values = list(values)

    def random(self) -> float:
        return self.values.pop(0)


class Counting(random.Random):
    """A stream that counts its calls of ``random()``."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self.count = 0

    def random(self) -> float:
        self.count += 1
        return super().random()


def test_sampler_forms() -> None:
    """P4-D2: each form draws through the method of ``random.Random`` that the decision names."""
    assert sampler(Dist.uniform(2, 4), Scripted(0.25))() == 2.5
    value = sampler(Dist.exponential(3600), Scripted(0.5))()
    assert value == pytest.approx(-math.log(0.5) * 3600, rel=1e-12, abs=0)
    triangular = Dist.triangular(0, 1, 4)
    low = sampler(triangular, Scripted(0.1))()
    high = sampler(triangular, Scripted(0.9))()
    assert low == pytest.approx(4 * math.sqrt(0.025), rel=1e-12, abs=0)
    assert high == pytest.approx(4 - 4 * math.sqrt(0.075), rel=1e-12, abs=0)
    constant = Scripted()  # an empty script raises if the sampler draws
    assert sampler(Dist.constant(5), constant)() == 5.0
    assert isinstance(sampler(Dist.constant(Decimal("5")), constant)(), float)
    assert sampler(Dist.gamma(2, 3), random.Random(11))() == random.Random(11).gammavariate(2.0, 3.0)


def test_sampler_converts_decimal_parameters_once() -> None:
    """The parameters are converted from ``Decimal`` with ``float()`` when the sampler is made, not at each draw:
    replacing the parameters of the (frozen) ``Dist`` afterwards does not change the draws."""
    dist = Dist.exponential(Decimal("2.5"))
    draw = sampler(dist, Scripted(0.5, 0.5))
    object.__setattr__(dist, "params", {"mean": Decimal("100")})
    assert draw() == pytest.approx(-math.log(0.5) * 2.5, rel=1e-12)
    assert draw() == pytest.approx(-math.log(0.5) * 2.5, rel=1e-12)


def test_sampler_refuses_an_unknown_form() -> None:
    with pytest.raises(ValueError, match="no draw for the form 'weibull'"):
        sampler(Dist("weibull", {"shape": Decimal(1)}), random.Random(1))  # ty: ignore[invalid-argument-type]


FORMS = [
    Dist.constant(5),
    Dist.exponential(3600),
    Dist.uniform(2, 4),
    Dist.triangular(0, 1, 4),
    Dist.gamma(2, 3),
    Dist.gamma(Decimal("0.5"), Decimal("1.5")),
]


@pytest.mark.parametrize("dist", FORMS, ids=lambda dist: dist.form)
def test_same_seed_same_draws(dist: Dist) -> None:
    """Two streams of one seed give equal values for every form, in one process (W53: nothing is compared across
    interpreters)."""
    first = sampler(dist, random.Random(9960600))
    second = sampler(dist, random.Random(9960600))
    assert [first() for _ in range(20)] == [second() for _ in range(20)]


def test_draw_counts() -> None:
    """``index`` draws one ``random()``, also for ``n`` of 1; a ``constant`` draws none; ``exponential``, ``uniform``
    and ``triangular`` one per value; ``gamma`` what ``gammavariate`` draws."""
    rng = Counting(1)
    assert index(rng, 1) == 0
    assert rng.count == 1
    for dist, per_value in (
        (Dist.constant(5), 0),
        (Dist.exponential(10), 1),
        (Dist.uniform(1, 2), 1),
        (Dist.triangular(0, 1, 2), 1),
    ):
        rng = Counting(2)
        draw: Callable[[], float] = sampler(dist, rng)
        for _ in range(7):
            draw()
        assert rng.count == 7 * per_value, dist.form
    rng, reference = Counting(3), Counting(3)
    draw = sampler(Dist.gamma(2, 3), rng)
    for _ in range(7):
        draw()
        reference.gammavariate(2.0, 3.0)
    assert rng.count == reference.count > 0


def test_index_is_floor_of_a_uniform_times_n() -> None:
    assert index(Scripted(0.0), 5) == 0
    assert index(Scripted(0.39999), 5) == 1
    assert index(Scripted(0.4), 5) == 2
    assert index(Scripted(math.nextafter(1.0, 0.0)), 5) == 4
    rng = random.Random(9960601)
    assert {index(rng, 3) for _ in range(200)} == {0, 1, 2}


@pytest.mark.parametrize("n", [0, -1])
def test_index_refuses_an_empty_choice(n: int) -> None:
    rng = Counting(4)
    with pytest.raises(ValueError, match="n >= 1"):
        index(rng, n)
    assert rng.count == 0
