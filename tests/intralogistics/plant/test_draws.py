"""Draws of the distribution forms and the draw rules of plan 4 (companion X-20, R-02, D-04; P4-D1, P4-D2; Task 51).

The ``ast`` check at the top lists the modules of plan 4 that draw; each task that created one of them added its file
name to ``DRAW_MODULES`` (Task 52 ``profiles.py``, Task 53 ``construction.py``, Task 54 ``generator.py``, Task 55
``reference.py``). Every module of the list exists, and the check fails for one that does not;
``test_the_draw_modules_that_exist`` pins the list. ``reference.py`` is also held to W80's rules of what a reference
policy reads and to P-04's draws by ``random()`` alone (``POLICY_MODULES``, ``policy_violations``).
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
DRAW_MODULES = ("draws.py", "profiles.py", "construction.py", "generator.py", "reference.py")

# The only module that may construct a ``random.Random`` (D-44's stream).
CONSTRUCTION_MODULE = "construction.py"

# The modules of the reference policies, held besides to W80 (what a policy reads) and to P-04's draws by ``random()``
# alone (``policy_violations``).
POLICY_MODULES = ("reference.py",)
FORBIDDEN_ATTRIBUTES = frozenset({"env", "coordinator"})
# Names a policy module does not use: each reaches attributes by a computed name, past the attribute checks.
REFLECTION = frozenset({"vars", "attrgetter", "methodcaller", "__import__", "eval", "exec", "globals", "locals"})
# The drawing methods of ``random.Random`` other than ``random()``, which a policy does not call (P-04).
OTHER_DRAWS = frozenset(
    name for name in dir(random.Random) if not name.startswith("_") and callable(getattr(random.Random, name))
) - {"random"}


def _annotation_nodes(tree: ast.AST) -> set[int]:
    """The ids of the nodes inside annotations (of arguments, assignments and returns)."""
    roots: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            roots.append(node.annotation)
        elif isinstance(node, ast.AnnAssign):
            roots.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            roots.append(node.returns)
    return {id(inner) for root in roots for inner in ast.walk(root)}


def _called(tree: ast.AST) -> set[int]:
    """The ids of the expressions called (the ``func`` of every call)."""
    return {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}


def _bases(tree: ast.AST) -> set[int]:
    """The ids of the expressions whose attribute is read (the ``value`` of every attribute)."""
    return {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Attribute)}


def _constant_name(node: ast.Call) -> str | None:
    """The attribute name of a ``getattr(x, "name", ...)`` call when it is a string constant."""
    name = node.args[1]
    return name.value if isinstance(name, ast.Constant) and isinstance(name.value, str) else None


def rule_violations(source: str, module: str) -> list[str]:
    """The draw rules of P4-D1 that the source of ``module`` breaks, as short messages: the built-in ``sum`` called
    (every sum of floats is ``math.fsum``, W53), a call of a function of the ``random`` module, a ``random.Random``
    constructed outside ``construction.py``, a name imported from ``random`` other than the class used in
    annotations, and any access to ``env.rng``, also as ``getattr(..., "rng")``.

    Aliases are refused rather than followed: the module or the class imported under another name, the module bound or
    passed as a value (``r = random``), a function of the module or the class referenced without a call outside an
    annotation (``f = random.random``, ``R = random.Random``), and ``getattr`` itself used as a value (``g =
    getattr``). The check sees direct forms only: a stream reached through a container, a helper of another module,
    ``importlib`` or ``sys.modules``, or an alias made in another module, is not seen."""
    found: list[str] = []
    tree = ast.parse(source)
    annotations, called, bases = _annotation_nodes(tree), _called(tree), _bases(tree)
    for node in ast.walk(tree):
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
            if isinstance(func, ast.Name) and func.id == "getattr" and len(node.args) >= 2:
                if _constant_name(node) == "rng":
                    found.append(f"line {node.lineno}: getattr(..., 'rng')")
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "random" and alias.asname not in (None, "random"):
                    found.append(f"line {node.lineno}: random imported as {alias.asname}")
        if isinstance(node, ast.ImportFrom) and node.module == "random":
            for alias in node.names:
                if alias.name != "Random":
                    found.append(f"line {node.lineno}: from random import {alias.name}")
                elif alias.asname not in (None, "Random"):
                    found.append(f"line {node.lineno}: Random imported as {alias.asname}")
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id == "random" and id(node) not in bases:
                found.append(f"line {node.lineno}: the random module used as a value")
            if node.id == "Random" and id(node) not in called and id(node) not in annotations:
                found.append(f"line {node.lineno}: Random referenced without a call")
            if node.id == "getattr" and id(node) not in called:
                found.append(f"line {node.lineno}: getattr used as a value")
        if isinstance(node, ast.Attribute):
            if node.attr == "rng":
                owner = ast.unparse(node.value)
                if owner == "env" or owner.endswith(".env"):
                    found.append(f"line {node.lineno}: {owner}.rng")
            if (
                isinstance(node.value, ast.Name)
                and node.value.id == "random"
                and id(node) not in called
                and id(node) not in annotations
            ):
                found.append(f"line {node.lineno}: random.{node.attr} referenced without a call")
    return found


def _exempt_owner(owner: ast.expr) -> bool:
    """``self``, ``super()`` and ``type(self)``: the policy's own object and class."""
    if isinstance(owner, ast.Name):
        return owner.id == "self"
    if isinstance(owner, ast.Call) and isinstance(owner.func, ast.Name):
        if owner.func.id == "super":
            return not owner.args
        if owner.func.id == "type":
            return len(owner.args) == 1 and isinstance(owner.args[0], ast.Name) and owner.args[0].id == "self"
    return False


def policy_violations(source: str) -> list[str]:
    """What a reference policy reads and draws (W80, P-04), broken by `source`: an attribute whose name starts with
    ``_`` on anything but ``self``, ``super()`` or ``type(self)``; an attribute ``env`` or ``coordinator``; a
    ``getattr`` whose name is one of these or is not a constant; a name of :data:`REFLECTION` (``vars``,
    ``operator.attrgetter`` and the like); and a call of a drawing method of ``random.Random`` other than ``random()``
    (:data:`OTHER_DRAWS`, by its name whatever it is called on).

    Direct forms only: ``self`` is exempt by its name (a method whose first parameter has another name, or a local
    named ``self``, is not checked), and an object reached through a helper of another module, or an attribute read by
    a method of a returned object, is not seen."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "getattr" and len(node.args) >= 2:
                text = _constant_name(node)
                if text is None:
                    found.append(f"line {node.lineno}: getattr with a computed name (W80)")
                elif text.startswith("_") or text in FORBIDDEN_ATTRIBUTES:
                    found.append(f"line {node.lineno}: getattr(..., {text!r}) (W80)")
            if isinstance(func, ast.Attribute) and func.attr in OTHER_DRAWS:
                found.append(f"line {node.lineno}: draw by {func.attr}(), not random() (P-04)")
        if isinstance(node, ast.Name) and node.id in REFLECTION:
            found.append(f"line {node.lineno}: {node.id} (W80)")
        if isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRIBUTES:
                found.append(f"line {node.lineno}: attribute {node.attr} (W80)")
            if node.attr in REFLECTION:
                found.append(f"line {node.lineno}: {node.attr} (W80)")
            if node.attr.startswith("_") and not _exempt_owner(node.value):
                found.append(f"line {node.lineno}: attribute {node.attr} of {ast.unparse(node.value)} (W80)")
    return found


def violations(source: str, module: str) -> list[str]:
    """The draw rules for every module, and W80 and P-04's for a module of :data:`POLICY_MODULES`."""
    return rule_violations(source, module) + (policy_violations(source) if module in POLICY_MODULES else [])


def test_no_builtin_sum_of_floats() -> None:
    """P4-D1, W53: the modules of plan 4 call no built-in ``sum``, no function of the ``random`` module and no
    ``env.rng``, and construct a ``random.Random`` in ``construction.py`` only.

    The reason for ``math.fsum``: ``sum([1.0, 1e100, 1.0, -1e100])`` is 2.0 on CPython 3.12 and later,
    which compensates, and 0.0 where the sum is plain left to right, as on PyPy 3.12;
    ``math.fsum`` is exactly 2.0 on both."""
    assert math.fsum([1.0, 1e100, 1.0, -1e100]) == 2.0
    for name in DRAW_MODULES:
        path = PLANT_DIR / name
        assert path.exists(), f"{name} is listed in DRAW_MODULES and does not exist"
        assert rule_violations(path.read_text(), name) == [], name


def test_w80_the_policy_modules_read_only_the_view_and_draw_by_random() -> None:
    """W80, P-04: the reference policies read no attribute whose name starts with ``_`` but their own, no ``env`` and
    no ``coordinator``, reach no attribute by a computed name, and draw with ``random()`` only."""
    for name in POLICY_MODULES:
        path = PLANT_DIR / name
        assert path.exists(), f"{name} is listed in POLICY_MODULES and does not exist"
        assert policy_violations(path.read_text()) == [], name


def test_the_draw_modules_that_exist() -> None:
    """``draws.py``, ``profiles.py``, ``construction.py``, ``generator.py`` and ``reference.py``, every module of plan 4
    that draws, are checked, and ``reference.py`` is the policy module; no other module of the plant package constructs
    a ``random.Random`` than ``construction.py`` (checked on the whole package, so that a module a task forgot to list
    is still seen)."""
    existing = ("draws.py", "profiles.py", "construction.py", "generator.py", "reference.py")
    assert DRAW_MODULES == existing
    assert POLICY_MODULES == ("reference.py",)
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
        ("import random as r\nx = r.random()", "draws.py", "random imported as r"),
        ("from random import Random as R\nx = R(1)", "generator.py", "Random imported as R"),
        ("def f(env):\n    return getattr(env, 'rng')('a')", "generator.py", "getattr(..., 'rng')"),
        # aliases made by assignment
        ("import random\nr = random\nx = r.random()", "draws.py", "the random module used as a value"),
        ("import random\nf = random.random\nx = f()", "draws.py", "random.random referenced without a call"),
        ("import random\nR = random.Random\nx = R(1)", "draws.py", "random.Random referenced without a call"),
        ("from random import Random\nR = Random\nx = R(1)", "draws.py", "Random referenced without a call"),
        ("g = getattr\ndef f(env):\n    return g(env, 'rng')", "generator.py", "getattr used as a value"),
        # W80 and P-04, reference.py only
        ("def f(view):\n    return view._plant", "reference.py", "attribute _plant of view"),
        ("def f(self, view):\n    return self.view._plant", "reference.py", "attribute _plant of self.view"),
        ("def f(agv):\n    return agv.env.now", "reference.py", "attribute env"),
        ("def f(self):\n    return self.env", "reference.py", "attribute env"),
        ("def f(fleet):\n    return fleet.coordinator", "reference.py", "attribute coordinator"),
        ("def f(view):\n    return getattr(view, '_plant')", "reference.py", "getattr(..., '_plant')"),
        ("def f(agv):\n    return getattr(agv, 'env')", "reference.py", "getattr(..., 'env')"),
        ("def f(x, name):\n    return getattr(x, name)", "reference.py", "computed name"),
        ("def f(x):\n    return type(x).__name__", "reference.py", "attribute __name__"),
        ("def f(x):\n    return super(type(x), x)._plant", "reference.py", "attribute _plant"),
        ("def f(view):\n    return vars(view)['_plant']", "reference.py", "vars (W80)"),
        ("import operator\ndef f(view):\n    return operator.attrgetter('x')(view)", "reference.py", "attrgetter"),
        ("def f(self, xs):\n    return self._rng.choice(xs)", "reference.py", "draw by choice()"),
        ("def f(rng, n):\n    return rng.randrange(n)", "reference.py", "draw by randrange()"),
    ],
)
def test_the_check_finds_what_it_forbids(source: str, module: str, expected: str) -> None:
    assert any(expected in message for message in violations(source, module))


def test_the_check_allows_what_it_permits() -> None:
    allowed = (
        "import math\nimport random\n"
        "def f(rng: random.Random, values: list[float]) -> float:\n"
        "    return math.fsum(values) + rng.random() + rng.expovariate(2.0)\n"
    )
    assert violations(allowed, "draws.py") == []
    assert violations("import random\nrng = random.Random(7)", "construction.py") == []
    policy = (
        "import random\nfrom random import Random\n"
        "class P(Base):\n"
        "    stream: random.Random | None = None\n"
        "    def __init__(self) -> None:\n"
        "        super().__init__()\n"
        "        self._rng: Random | None = None\n"
        "    def attach(self, rng: random.Random) -> None:\n"
        "        self._rng = rng\n"
        "    def name(self) -> str:\n"
        "        return type(self).__name__\n"
        "    def choose(self, view, pallet) -> random.Random:\n"
        "        return view.free_slots()[: int(self._rng.random())], pallet.holder, getattr(pallet, 'sku')\n"
    )
    assert violations(policy, "reference.py") == []
    # W80 binds the policy module only: the plant's other modules read their private links
    private = "def f(view, x, name):\n    return view._plant, view.env, getattr(x, name), x.choice([1])"
    assert violations(private, "generator.py") == []
    assert len(violations(private, "reference.py")) == 4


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
