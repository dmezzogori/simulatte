"""Every program with a Run button prints the output that its page shows after it."""

from __future__ import annotations

import re
import sys
import types
from pathlib import Path

import pytest

from tests.docs_output import assert_same_output

DOCS = Path(__file__).resolve().parents[1] / "docs"
RUN = re.compile(r"```python \{ \.run \}\n(.*?)\n```\n(.*?)(?=```python \{ \.run \}|\Z)", re.DOTALL)
OUTPUT = re.compile(r"```text\n(.*?\n)```", re.DOTALL)
# The numbers that these two print depend on the platform; tests/intralogistics/test_examples.py checks the other lines.
DRAWN = {"plant/examples/plant-reference.md", "plant/examples/plant-user-policy.md"}
PAGES = sorted(
    {p.relative_to(DOCS).as_posix() for p in DOCS.rglob("*.md") if RUN.search(p.read_text(encoding="utf-8"))} - DRAWN
)


@pytest.mark.timeout(600)
@pytest.mark.parametrize("page", PAGES)
def test_every_run_block_prints_the_output_its_page_shows(page, tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    text = (DOCS / page).read_text(encoding="utf-8")
    for index, (code, after) in enumerate(RUN.findall(text), start=1):
        shown = OUTPUT.search(after) or OUTPUT.search(text)  # an example page shows the output above its long script
        assert shown is not None, f"{page}: block {index} shows no output"
        module = types.ModuleType("__main__")
        monkeypatch.setitem(sys.modules, "__main__", module)
        exec(compile(code, f"{page}:block-{index}", "exec"), module.__dict__)
        assert_same_output(capsys.readouterr().out, shown.group(1), f"{page}: block {index} prints something else")
