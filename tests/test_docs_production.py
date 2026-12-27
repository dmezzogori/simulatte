"""The Production control pages and the reinforcement-learning page show the output their programs print.

``tests/test_docs_pages.py`` runs the ``{ .run }`` blocks, each a whole program. A plain block after one is lines the
page tells the reader to add at the end of the file, so it runs after that program and must print the shown lines
after the program's own.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.docs_output import assert_same_output

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PLAIN_BLOCK = re.compile(r"```python\n(.*?)\n```", re.DOTALL)
SHOWN = re.compile(
    r"```python( \{ \.run \})?\n((?:(?!```).)*?)\n```\n(?:\n[^`\n][^\n]*\n)?\n```text\n((?:[^`\n][^\n]*\n|\n)*)```",
    re.DOTALL,
)

# The pages with one block shown as an addition to the program before it.
ADDITIONS = ("tutorials/basic-manufacturing-system.md", "tutorials/multi-run-experiments.md")


def shown_blocks(page: str) -> list[tuple[bool, str, str]]:
    """The blocks of `page` that show their output: whether it has a Run button, the code and the output."""
    text = (DOCS / page).read_text(encoding="utf-8")
    return [(bool(run), code, output) for run, code, output in SHOWN.findall(text)]


@pytest.mark.timeout(600)
@pytest.mark.parametrize("page", ADDITIONS)
def test_an_addition_prints_its_lines_after_those_of_the_program(page: str, capsys: pytest.CaptureFixture[str]) -> None:
    blocks = shown_blocks(page)
    ((index, code, output),) = [(i, code, output) for i, (run, code, output) in enumerate(blocks) if not run]
    _, program, printed = blocks[index - 1]
    exec(compile(f"{program}\n{code}", f"{page}:addition", "exec"), {"__name__": "__main__"})
    assert_same_output(capsys.readouterr().out, printed + output, f"{page}: the addition prints something else")


@pytest.mark.timeout(600)
def test_the_parallel_step_prints_what_the_sequential_one_does(tmp_path: Path) -> None:
    """The last step of the Runner tutorial replaces everything below the functions of step 1, and says that the
    file then prints the lines of steps 1 and 2. The file is run as a script, as the reader runs it: a line left
    outside the guard would run again in every worker."""
    page = "tutorials/multi-run-experiments.md"
    ((_, sequential, output), (_, _, paired_output)) = shown_blocks(page)
    (parallel,) = [
        block for block in PLAIN_BLOCK.findall((DOCS / page).read_text(encoding="utf-8")) if "parallel=True" in block
    ]
    head, loops = sequential.split("results = {}\n", 1)
    assert "Runner(" in loops and "Runner(" not in head
    (tmp_path / "seeds.py").write_text(head + parallel + "\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "seeds.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=500
    )
    assert_same_output(
        done.stdout, output + paired_output, f"{page}: the parallel step prints the lines of steps 1 and 2"
    )


@pytest.mark.timeout(300)
def test_the_reinforcement_learning_page_prints_the_output_it_shows(tmp_path: Path) -> None:
    pytest.importorskip("gymnasium")
    ((run, code, output),) = shown_blocks("guides/reinforcement-learning.md")
    assert not run, "Gymnasium is not in the browser's Python: the block has no Run button"
    (tmp_path / "release_env.py").write_text(code + "\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "release_env.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=250
    )
    assert_same_output(done.stdout, output, "the page shows the script's output")
