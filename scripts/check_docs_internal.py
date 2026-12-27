# scripts/check_docs_internal.py
"""Find internal references in the site's sources and docstrings, and long paragraphs in its pages.

An internal reference is a code of the development files (a scenario, rule, decision or work-item id, a section
sign) or a path into ``specs/`` or ``plans/``. A reader of the site cannot follow one, so no page under ``docs/`` and
no docstring under ``src/simulatte`` may hold any.

    uv run python scripts/check_docs_internal.py
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SRC = ROOT / "src" / "simulatte"

# The most words a paragraph of a page may have.
PARAGRAPH_WORD_LIMIT = 120

_START = r"(?<![A-Za-z0-9_])"
_END = r"(?![A-Za-z0-9_])"

# Each alternative is a shape that only a development file gives a meaning to. Shapes that are also ordinary names
# are left out on purpose: one letter and one digit (`N1`, `B2`, `S1` are node, vehicle and SKU names) and a letter,
# a hyphen and one digit (`A-1` is a vehicle). Such a code is still caught where a word or its brackets mark it.
CODE = re.compile(
    "|".join(
        (
            # A reference to a development file by a number: "ruling R1", "decision M7", "design section 9", "plan 2".
            r"\b(?:ruling|decision|design|spec|global|plan)\s+(?:section\s+)?[A-Z]?\d[\w.]*",
            # Codes alone in brackets: "(P3)", "(D3)", "(W71, W73)".
            r"\([A-Z]\d{1,3}(?:, [A-Z]\d{1,3})*\)",
            _START + r"SR-\d{2}[A-D]?" + _END,  # reference scenarios
            _START + r"AC-\d{2}" + _END,  # acceptance criteria
            _START + r"[ACDEFGKMPRSTX]-\d{2}" + _END,  # rule ids of the plant specification
            _START + r"P\d-D\d{1,2}" + _END,  # decisions of a plan
            _START + r"SP[1-9]" + _END,  # sub-projects
            _START + r"W\d{2,3}" + _END,  # review work items
            _START + r"D\d{2,3}" + _END,  # design decisions
            _START + r"R\d{2}" + _END,  # rulings
            r"§\s?\d",  # a section of a specification
        )
    )
)
PATH = re.compile(r"(?<![\w./-])(?:specs|plans)/")

_FENCE = re.compile(r"^\s*(```|~~~)")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
_NOT_PROSE = re.compile(r"^\s*(?:\||#|:::|<|!\[|---\s*$)")


def count(text: str) -> int:
    """The number of internal references in `text`; each code of a bracketed list counts."""
    codes = sum(m.group().count(",") + 1 if m.group().startswith("(") else 1 for m in CODE.finditer(text))
    return codes + len(PATH.findall(text))


def docstrings(source: str) -> list[str]:
    """The docstrings of a module's source: of the module, its classes and functions, and of attributes."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for index, statement in enumerate(node.body):
            if not (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)):
                continue
            if not isinstance(statement.value.value, str):
                continue
            if index == 0 or isinstance(node.body[index - 1], ast.Assign | ast.AnnAssign):
                found.append(statement.value.value)
    return found


# The upgrading note maps the values of earlier versions to the present ones, so it shows the old values.
NOT_COUNTED = {"development/upgrading.md"}


def long_paragraphs(text: str, limit: int = PARAGRAPH_WORD_LIMIT) -> list[tuple[int, int]]:
    """The (line, words) of each paragraph of a Markdown `text` with more than `limit` words.

    A paragraph is a run of lines between blank lines; each list item is one of its own. Fenced code, tables,
    headings, HTML and mkdocstrings directives are not prose and are not counted.
    """
    found: list[tuple[int, int]] = []
    start, words, fenced = 0, 0, False

    def close() -> None:
        nonlocal words
        if words > limit:
            found.append((start, words))
        words = 0

    for number, line in enumerate(text.splitlines(), start=1):
        if _FENCE.match(line):
            close()
            fenced = not fenced
        elif fenced:
            continue
        elif not line.strip() or _NOT_PROSE.match(line):
            close()
        else:
            if _LIST_ITEM.match(line):
                close()
            if not words:
                start = number
            words += len(line.split())
    close()
    return found


def problems() -> list[str]:
    """One line for each page or module with internal references, and for each paragraph over the limit."""
    found: list[str] = []
    for path in sorted(DOCS.rglob("*.md")):
        page, text = path.relative_to(DOCS).as_posix(), path.read_text(encoding="utf-8")
        if page not in NOT_COUNTED and (n := count(text)):
            found.append(f"{page}: {n} internal references")
        found += [f"{page}:{line}: paragraph of {words} words" for line, words in long_paragraphs(text)]
    for path in sorted(SRC.rglob("*.py")):
        if n := sum(count(d) for d in docstrings(path.read_text(encoding="utf-8"))):
            found.append(f"{path.relative_to(SRC.parent).as_posix()}: {n} internal references in docstrings")
    return found


if __name__ == "__main__":
    lines = problems()
    print("\n".join(lines) or "OK: no internal reference and no long paragraph.")
    sys.exit(bool(lines))
