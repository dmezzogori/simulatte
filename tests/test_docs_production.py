"""The Production control pages and the reinforcement-learning page show the output their programs print.

A block followed by a ``text`` block is run and compared with it. A ``{ .run }`` block is a whole program. A plain
block after one is lines the page tells the reader to add at the end of the file, so it runs after that program and
must print the shown lines after the program's own.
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
RUN_BLOCK = re.compile(r"```python \{ \.run \}\n(.*?)\n```", re.DOTALL)
PLAIN_BLOCK = re.compile(r"```python\n(.*?)\n```", re.DOTALL)
SHOWN = re.compile(
    r"```python( \{ \.run \})?\n((?:(?!```).)*?)\n```\n(?:\n[^`\n][^\n]*\n)?\n```text\n((?:[^`\n][^\n]*\n|\n)*)```",
    re.DOTALL,
)

# page -> the number of its { .run } blocks, each of which shows its output. The count is the escape guard: a block
# added without its output, or with a sentence too many before it, fails here.
PAGES = {
    "guides/production-planning.md": 1,
    "tutorials/basic-manufacturing-system.md": 2,
    "tutorials/release-control-and-dispatching.md": 4,
    "tutorials/shopfloor-extensibility.md": 3,
    "tutorials/comparing-release-policies.md": 3,
    "tutorials/multi-run-experiments.md": 1,
    "production/write-a-release-rule.md": 1,
}
# page -> the number of blocks shown as additions to the program before them.
ADDITIONS = {"tutorials/basic-manufacturing-system.md": 1, "tutorials/multi-run-experiments.md": 1}


def shown_blocks(page: str) -> list[tuple[bool, str, str]]:
    """The blocks of `page` that show their output: whether it has a Run button, the code and the output."""
    text = (DOCS / page).read_text(encoding="utf-8")
    return [(bool(run), code, output) for run, code, output in SHOWN.findall(text)]


@pytest.mark.timeout(600)
@pytest.mark.parametrize("page", PAGES)
def test_the_production_pages_print_the_output_they_show(page: str, capsys: pytest.CaptureFixture[str]) -> None:
    text = (DOCS / page).read_text(encoding="utf-8")
    assert len(RUN_BLOCK.findall(text)) == PAGES[page], f"{page}: expected {PAGES[page]} run blocks"
    blocks = shown_blocks(page)
    assert sum(run for run, _, _ in blocks) == PAGES[page], f"{page}: every run block shows its output"
    assert sum(not run for run, _, _ in blocks) == ADDITIONS.get(page, 0), f"{page}: additions that show an output"
    program, printed = "", ""
    for index, (run, code, output) in enumerate(blocks):
        source = code if run else f"{program}\n{code}"
        exec(compile(source, f"{page}:block-{index + 1}", "exec"), {"__name__": "__main__"})
        out = capsys.readouterr().out
        if run:
            program, printed = code, out
            assert_same_output(out, output, f"{page}: block {index + 1} no longer prints what the page shows")
        else:
            assert_same_output(
                out, printed + output, f"{page}: the addition {index + 1} no longer prints what the page shows"
            )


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
