"""The pages of "Observe and experiment", the event catalogue and the command-line reference.

Every program that a page shows with its output is run and the two are compared; the event catalogue is compared with
the registered event types and the command-line reference with the parser's options, so that none is missing.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.docs_output import assert_same_output

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OBSERVE = DOCS / "observe"

# A `python` block, with or without a Run button, followed by the `text` block of its output.
SHOWN = re.compile(r"```python( \{ \.run \})?\n((?:(?!```).)*?)\n```\n\n```text\n(.*?\n)```", re.DOTALL)
RUN_BLOCK = re.compile(r"```python \{ \.run \}\n(.*?)\n```", re.DOTALL)


def shown_blocks(page: Path) -> list[tuple[bool, str, str]]:
    """The blocks of `page` that show their output: whether it has a Run button, the code and the output."""
    return [(bool(run), code, output) for run, code, output in SHOWN.findall(page.read_text(encoding="utf-8"))]


# Pages whose programs run in the browser: every Run block shows its output, and prints it.
RUN_BLOCKS = {"events-and-kpis.md": 4, "kpi-reference.md": 1, "reproducibility.md": 4, "logging.md": 1}


@pytest.mark.parametrize("name", RUN_BLOCKS)
def test_the_run_blocks_print_the_output_they_show(name: str, capsys: pytest.CaptureFixture[str]) -> None:
    page = OBSERVE / name
    count = RUN_BLOCKS[name]
    assert len(RUN_BLOCK.findall(page.read_text(encoding="utf-8"))) == count, f"{name}: expected {count} run blocks"
    blocks = [(code, output) for run, code, output in shown_blocks(page) if run]
    assert len(blocks) == count, f"{name}: every run block shows its output"
    for index, (code, output) in enumerate(blocks):
        exec(compile(code, f"{name}:block-{index + 1}", "exec"), {"__name__": "__main__"})
        assert_same_output(
            capsys.readouterr().out, output, f"{name}: block {index + 1} no longer prints what the page shows"
        )


# Pages whose complete program writes a trace: a plain block, run as a script in a directory of its own.
SCRIPTS = {"traces.md": "run.simtrace", "emitting-events.md": "inspection.simtrace"}


@pytest.mark.parametrize("name", SCRIPTS)
def test_the_complete_programs_that_record_a_trace_run(name: str, tmp_path: Path) -> None:
    from simulatte.trace import Trace

    ((code, output),) = [(code, output) for run, code, output in shown_blocks(OBSERVE / name) if not run]
    (tmp_path / "program.py").write_text(code + "\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "program.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=300
    )
    assert_same_output(done.stdout, output, f"{name}: the page shows the program's output")
    recorded = Trace.open(tmp_path / SCRIPTS[name])
    recorded.check()
    assert recorded.verify()


# The experiments page builds a project of three files and runs it. The run id depends on the installed packages, so
# the page shortens it; the counts are compared exactly and the figures of the tables within a tolerance, since the
# last digits of a float can differ between platforms.
EXPERIMENTS = OBSERVE / "experiments.md"
BASELINE = "wl_norm_level=5.0/base"


def experiment_files() -> dict[str, str]:
    text = EXPERIMENTS.read_text(encoding="utf-8")
    (model,) = re.findall(r"```python\n(from dataclasses import.*?)\n```", text, re.DOTALL)
    (bundle,) = re.findall(r"```toml\n(.*?)\n```", text, re.DOTALL)
    (definition,) = re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)
    return {"shop.py": model, "pyproject.toml": bundle, "norms.experiment.json": definition}


def table_rows(text: str, columns: int) -> dict[tuple[str, str], list[str]]:
    """The rows of the page's result tables that have `columns` cells, by configuration and KPI."""
    rows = {}
    for line in text.splitlines():
        cells = line.split()
        if len(cells) == columns and cells[0].startswith("wl_norm_level=") and cells[1].startswith("shopfloor/"):
            rows[cells[0], cells[1]] = cells[2:]
    return rows


@pytest.mark.timeout(600)
def test_the_experiments_page_project_runs_as_the_page_says(tmp_path: Path) -> None:
    for name, content in experiment_files().items():
        (tmp_path / name).write_text(content + "\n", encoding="utf-8")
    command = [sys.executable, "-m", "simulatte", "experiment"]
    ran = subprocess.run(
        [*command, "run", "norms.experiment.json", "--json"], cwd=tmp_path, capture_output=True, text=True, timeout=540
    )
    assert ran.returncode == 0, ran.stderr
    outcome = json.loads(ran.stdout)
    assert outcome["status"] == "completed"
    page = EXPERIMENTS.read_text(encoding="utf-8")
    for item in outcome["configurations"]:
        counts = "\t".join(str(count) for count in item["counts"].values())
        assert f"{item['label']}\t{counts}\n" in page, "the page shows the counts of each configuration"

    reported = subprocess.run(
        [*command, "results", outcome["run_id"], "--baseline", BASELINE, "--json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert reported.returncode == 0, reported.stderr
    report = json.loads(reported.stdout)
    shown = table_rows(page, 9)  # configuration, kpi, succeeded, n, mean, half-width, lower, upper, state
    assert len(shown) == len(report["rows"]) == 6
    for row in report["rows"]:
        succeeded, n, mean, half_width, lower, upper, state = shown[row["label"], row["kpi"]]
        estimate = row["estimate"]
        assert (int(succeeded), int(n), state) == (row["n_succeeded"], estimate["n"], estimate["state"])
        assert [float(mean), float(half_width), float(lower), float(upper)] == pytest.approx(
            [estimate[key] for key in ("mean", "half_width", "lower", "upper")], rel=1e-3
        )
    paired = table_rows(page, 10)  # configuration, kpi, n, mean, half-width, lower, upper, state, missing, removed
    assert len(paired) == len(report["paired"]) == 4
    for row in report["paired"]:
        n, mean, half_width, lower, upper, state, missing, removed = paired[row["label"], row["kpi"]]
        estimate = row["estimate"]
        assert (int(n), state, int(missing), int(removed)) == (row["n"], estimate["state"], 0, 0)
        assert [float(mean), float(half_width), float(lower), float(upper)] == pytest.approx(
            [estimate[key] for key in ("mean", "half_width", "lower", "upper")], rel=1e-3
        )

    # The script of "From Python" finds the same run in the store and prints the paired differences.
    ((script, output),) = [
        (code, output) for run, code, output in shown_blocks(EXPERIMENTS) if "ExperimentReport" in code
    ]
    (tmp_path / "sweep.py").write_text(script + "\n", encoding="utf-8")
    swept = subprocess.run(
        [sys.executable, "sweep.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=540
    )
    assert swept.stdout.splitlines()[0] == output.splitlines()[0] == "completed 30"
    figures = re.compile(r"^(\S+ \S+): (\S+) ± (\S+)$", re.MULTILINE)
    assert [m[0] for m in figures.findall(swept.stdout)] == [m[0] for m in figures.findall(output)]
    assert [float(x) for m in figures.findall(swept.stdout) for x in m[1:]] == pytest.approx(
        [float(x) for m in figures.findall(output) for x in m[1:]], abs=2e-3
    )


# The event catalogue: one table row for each registered event type, with its anchor, its class and its fields in
# order. A field that is not a string has its type first in the brackets after its name, and one that can be None
# has "null" there.
CATALOGUE = DOCS / "reference" / "events.md"
ROW = re.compile(r'^\| <a id="([a-z_.]+)"></a>`([a-z_.]+)`<br>`(\w+)` \| .*? \| (.*) \|$', re.MULTILINE)
FIELD = re.compile(r"(?:^|, )`(\w+)`(?: \(((?:[^()]|\([^()]*\))*)\))?")
TYPE_WORDS = {"int": "int", "float": "float", "bool": "bool", "array": "list", "map": "map", "any": "any value"}


# The built-in event types are listed in an interpreter of their own: in a whole test run other tests register event
# types and load modules again, so this process's registry is not the library's alone.
LIST_EVENT_TYPES = """
import json
import simulatte.intralogistics.plant
import simulatte.policies
import simulatte.psp
import simulatte.server
import simulatte.shopfloor
from simulatte.events import CATALOG, Event


def subclasses(cls):
    return [found for sub in cls.__subclasses__() for found in (sub, *subclasses(sub))]


classes = {vars(cls)["type_name"]: cls for cls in subclasses(Event) if "type_name" in vars(cls)}
print(json.dumps({
    name: {
        "class": cls.__name__,
        "fields": [[field.name, field.wire_type, field.nullable] for field in CATALOG.get(name).fields],
    }
    for name, cls in classes.items()
}))
"""


def test_the_event_catalogue_lists_every_built_in_event_type_with_its_fields() -> None:
    done = subprocess.run([sys.executable, "-c", LIST_EVENT_TYPES], capture_output=True, text=True, check=True)
    types = json.loads(done.stdout)
    found = ROW.findall(CATALOGUE.read_text(encoding="utf-8"))
    assert all(anchor == name for anchor, name, _, _ in found), "the anchor of a row is its event type"
    rows = {name: (cls, fields) for _, name, cls, fields in found}
    assert sorted(rows) == sorted(types), "the page has one row for each built-in event type, and no other"
    for name, (cls, fields) in rows.items():
        assert cls == types[name]["class"], f"{name}: the page names the class {types[name]['class']}"
        listed = FIELD.findall(fields)
        declared = types[name]["fields"]
        assert [field for field, _ in listed] == [field for field, _, _ in declared], f"{name}: the fields, in order"
        for (field, note), (_, wire_type, nullable) in zip(listed, declared):
            if wire_type != "str":
                assert note.startswith(TYPE_WORDS[wire_type]), f"{name}.{field} is {TYPE_WORDS[wire_type]}"
            if nullable:
                assert "null" in note, f"{name}.{field} can be null"


# The command-line reference: every command, subcommand and option of the parser is on the page, in its section.
CLI = DOCS / "reference" / "cli.md"


def cli_parsers() -> dict[str, argparse.ArgumentParser]:
    """The parser of each command, built as `simulatte.cli.main` builds it."""
    from simulatte.execution.command import (
        add_arguments,
        add_experiment_arguments,
        add_replay_arguments,
        add_store_arguments,
    )
    from simulatte.execution.workers_cli import add_workers_arguments

    parsers = {name: argparse.ArgumentParser(prog=name) for name in ("run", "studio", "experiment", "replay")}
    parsers |= {name: argparse.ArgumentParser(prog=name) for name in ("store", "workers")}
    add_arguments(parsers["run"])
    add_arguments(parsers["studio"], headless=False)
    add_experiment_arguments(parsers["experiment"])
    add_replay_arguments(parsers["replay"])
    add_store_arguments(parsers["store"])
    add_workers_arguments(parsers["workers"])
    return parsers


def names_of(parser: argparse.ArgumentParser) -> set[str]:
    """The option strings and subcommand names of `parser` and of its subcommands."""
    names: set[str] = set()
    for action in parser._actions:
        names.update(option for option in action.option_strings if option.startswith("--") and option != "--help")
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                names.add(name)
                names |= names_of(sub)
    return names


def test_the_command_line_reference_names_every_command_and_option() -> None:
    import inspect

    from simulatte import cli

    text = CLI.read_text(encoding="utf-8")
    sections = dict(re.findall(r"^## `simulatte (\w+)`\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL))
    commands = set(re.findall(r'add_parser\(\s*"(\w+)"', inspect.getsource(cli)))
    assert commands == set(sections), "the page has one section for each command of the parser"
    for command, parser in cli_parsers().items():
        section = sections[command]
        if command == "studio":  # its options are those of `run` and of `view`, named in its section
            assert "--port" in section and "--no-browser" in section
        for name in sorted(names_of(parser)):
            found = re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", section)
            assert found, f"simulatte {command}: {name} is not on the page"
    for option in ("--port", "--no-browser"):
        assert option in sections["view"]
