from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKER_PATH = ROOT / "scripts" / "check_docs_internal.py"
LOWER = "lower the ceilings with `uv run python scripts/check_docs_internal.py --update`"


def _checker_module():
    spec = importlib.util.spec_from_file_location("check_docs_internal", CHECKER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("the load scenario SR-04 and SR-03A (W96, W103), by G-36 and AC-53", 6),
        ("see §16.4 of specs/2026-12-02-plant-warehouse-model.md and plans/", 3),
        ("ruling R1, decision M7, design section 9, plan 2 and P3-D5 of SP5 (D103)", 7),
        ("sr01_config() and sr04_config() write SHA-256 hashes as UTF-8", 0),
        ("vehicles A-1 and AB-10 run from N1 to B2 with (S1, 4) on aisle:W1", 0),
        ("a design of 3 fleets, Python 3.12, an Apple M4 Pro, examples/plans/a.py", 0),
    ],
)
def test_count_matches_internal_references_only(text: str, expected: int) -> None:
    assert _checker_module().count(text) == expected


def test_docstrings_are_read_without_comments() -> None:
    source = '"""Module (W1)."""\n# a comment, W96\nclass A:\n    """Class."""\n    x = 1\n    """Attribute."""\n'
    assert _checker_module().docstrings(source) == ["Module (W1).", "Class.", "Attribute."]


def test_long_paragraphs_count_prose_only() -> None:
    long = " ".join(["word"] * 7)
    text = (
        f"# {long}\n\n{long}\n{long}\n\n- {long}\n- {long}\n\n```python\n{long}\n{long}\n```\n\n| {long} | {long} |\n"
    )
    assert _checker_module().long_paragraphs(text, limit=10) == [(3, 14)]


def test_ceilings_are_only_lowered() -> None:
    lowered = _checker_module().lowered({"a.md": 2, "b.md": 9, "new.md": 4}, {"a.md": 5, "b.md": 3, "c.md": 1})
    assert lowered == {"a.md": 2, "b.md": 3}


def test_pages_stay_under_their_ceilings() -> None:
    checker = _checker_module()
    problems = checker.over(checker.docs_counts(), checker.load()["docs"])
    assert not problems, "\n".join(problems)


def test_docstrings_stay_under_their_ceilings() -> None:
    checker = _checker_module()
    problems = checker.over(checker.docstring_counts(), checker.load()["docstrings"])
    assert not problems, "\n".join(problems)


def test_ceilings_are_the_present_counts() -> None:
    checker = _checker_module()
    data = checker.load()
    assert checker.lowered(checker.docs_counts(), data["docs"]) == data["docs"], LOWER
    assert checker.lowered(checker.docstring_counts(), data["docstrings"]) == data["docstrings"], LOWER


def test_migrated_pages_have_no_reference_and_no_long_paragraph() -> None:
    checker = _checker_module()
    data = checker.load()
    for page in data["migrated"]:
        assert page not in data["docs"], f"{page} is migrated and still has a ceiling"
        long = checker.long_paragraphs((checker.DOCS / page).read_text(encoding="utf-8"))
        assert not long, f"{page}: paragraphs over {checker.PARAGRAPH_WORD_LIMIT} words at {long}"
