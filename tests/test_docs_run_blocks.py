from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "examples"
EXAMPLES = ROOT / "examples"

# doc page -> example script that must be embedded verbatim in a { .run } block
PAIRS = {
    "benchmark-shops.md": "gallery_benchmark_shops.py",
    "dispatching-stateless.md": "gallery_dispatching_stateless.py",
    "dispatching-parameterized.md": "gallery_dispatching_parameterized.py",
    "dispatching-focus.md": "gallery_dispatching_focus.py",
    "release-workload.md": "gallery_release_workload.py",
    "release-wip.md": "gallery_release_wip.py",
    "release-triggers.md": "gallery_release_triggers.py",
}

RUN_BLOCK = re.compile(r"```python \{ \.run \}\n(.*?)\n```", re.DOTALL)


def test_run_blocks_match_example_files() -> None:
    for doc_name, script_name in PAIRS.items():
        doc = (DOCS / doc_name).read_text(encoding="utf-8")
        script = (EXAMPLES / script_name).read_text(encoding="utf-8")
        blocks = RUN_BLOCK.findall(doc)
        assert blocks, f"{doc_name}: no `python {{ .run }}` block found"
        assert len(blocks) == 1, f"{doc_name}: expected exactly one `python {{ .run }}` block, found {len(blocks)}"
        # The embedded block must equal the script file (trailing newline tolerant).
        assert blocks[0].strip("\n") == script.strip("\n"), f"{doc_name} embedded code has drifted from {script_name}"


def test_pairs_cover_all_gallery_scripts() -> None:
    scripts = sorted(p.name for p in EXAMPLES.glob("gallery_*.py"))
    assert sorted(PAIRS.values()) == scripts


# intralogistics.md embeds eight scripts, in document order.
INTRALOGISTICS_BLOCKS = [
    "intralogistics_simple.py",
    "intralogistics_intermediate.py",
    "intralogistics_advanced.py",
    "intralogistics_traffic.py",
    "intralogistics_components.py",
    "plant_warehouse.py",
    "plant_reference.py",
    "plant_user_policy.py",
]


def test_intralogistics_run_blocks_match_example_files() -> None:
    doc = (DOCS / "intralogistics.md").read_text(encoding="utf-8")
    blocks = RUN_BLOCK.findall(doc)
    # The exact count is the escape guard: adding/removing an embedded block forces a test update.
    assert len(blocks) == len(INTRALOGISTICS_BLOCKS), (
        f"intralogistics.md: expected {len(INTRALOGISTICS_BLOCKS)} run blocks, found {len(blocks)}"
    )
    for block, script_name in zip(blocks, INTRALOGISTICS_BLOCKS, strict=True):
        script = (EXAMPLES / script_name).read_text(encoding="utf-8")
        assert block.strip("\n") == script.strip("\n"), f"intralogistics.md block has drifted from {script_name}"


# The guides of the fleet layer and of the plant: every { .run } block executes, as the layout guide's do
# (tests/layout/test_acceptance.py). The counts are the escape guard.
FLEET_LAYER_GUIDES = {"plant.md": 6}


def test_the_run_blocks_of_the_fleet_layer_guides_execute() -> None:
    for name, count in FLEET_LAYER_GUIDES.items():
        guide = (ROOT / "docs" / "guides" / name).read_text(encoding="utf-8")
        blocks = RUN_BLOCK.findall(guide)
        assert len(blocks) == count, f"{name}: expected {count} run blocks, found {len(blocks)}"
        for index, block in enumerate(blocks):
            exec(compile(block, f"{name}:block-{index + 1}", "exec"), {"__name__": "__main__"})


# The plant guide's first plant and the examples page's plant mini are `examples/plant_mini.py`, written as plain
# `python` blocks: the script records a trace, which needs the thread that the browser's Python cannot start, so neither
# block has a Run button. Both are equal to the file, and the guide's block runs here in a directory of its own.
PLAIN_BLOCK = re.compile(r"```python\n(.*?)\n```", re.DOTALL)
MINI_PAGES = (ROOT / "docs" / "guides" / "plant.md", DOCS / "intralogistics.md")


def mini_blocks(page: Path) -> list[str]:
    return [block for block in PLAIN_BLOCK.findall(page.read_text(encoding="utf-8")) if block.startswith('"""A mini')]


def test_the_plant_mini_example_is_equal_in_the_guide_and_on_the_examples_page() -> None:
    script = (EXAMPLES / "plant_mini.py").read_text(encoding="utf-8")
    for page in MINI_PAGES:
        blocks = mini_blocks(page)
        assert len(blocks) == 1, f"{page.name}: expected one plant mini block, found {len(blocks)}"
        assert blocks[0].strip("\n") == script.strip("\n"), f"{page.name}: the block has drifted from plant_mini.py"


def test_the_plant_guides_first_plant_runs_and_records_its_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from simulatte.trace import Trace

    (block,) = mini_blocks(MINI_PAGES[0])
    monkeypatch.chdir(tmp_path)
    exec(compile(block, "plant.md:a-first-plant", "exec"), {"__name__": "__main__"})
    output = capsys.readouterr().out.splitlines()
    assert re.fullmatch(r"t = 10800 s; \d+ orders issued, \d+ completed", output[0])
    assert re.fullmatch(r"orders_due_completed \d+ of \d+ due in the window, orders_completed \d+", output[1])
    assert output[2].startswith("late share ")
    assert [line.split(":")[0] for line in output[3:]] == ["fleet A", "fleet B", "fleet C"]
    # The orders are SR-01's own at a fixed interval, so the guide's output is the script's, line for line.
    shown = MINI_PAGES[0].read_text(encoding="utf-8").splitlines()
    assert all(line in shown for line in output), "the guide shows the output of the script"
    trace = tmp_path / "plant_mini.simtrace"
    assert trace.is_file(), "the script writes its trace to the current directory"
    recorded = Trace.open(trace)
    recorded.check()
    assert recorded.verify()


# The examples page's realistic plant is `examples/plant_realistic.py`, a plain `python` block (its run takes about 27 s
# on bigboss, too long for a Run button). Its orders are drawn, so the numbers it prints depend on the platform (W91):
# the test compares only what does not depend on the draws, the plant's counts (and that the sizer warns of nothing).
REALISTIC_PAGE = DOCS / "intralogistics.md"


def realistic_blocks() -> list[str]:
    return [
        block
        for block in PLAIN_BLOCK.findall(REALISTIC_PAGE.read_text(encoding="utf-8"))
        if block.startswith('"""A realistic')
    ]


def test_the_realistic_plant_example_is_equal_on_the_examples_page() -> None:
    script = (EXAMPLES / "plant_realistic.py").read_text(encoding="utf-8")
    blocks = realistic_blocks()
    assert len(blocks) == 1, f"expected one realistic plant block, found {len(blocks)}"
    assert blocks[0].strip("\n") == script.strip("\n"), "the block has drifted from plant_realistic.py"


@pytest.mark.timeout(600)
def test_the_realistic_plant_runs_with_named_policies_and_prints_its_kpis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (block,) = realistic_blocks()
    monkeypatch.chdir(tmp_path)
    scope = {"__name__": "__main__"}
    exec(compile(block, "intralogistics.md:plant-realistic", "exec"), scope)
    output = capsys.readouterr().out.splitlines()
    page = REALISTIC_PAGE.read_text(encoding="utf-8").splitlines()
    # The counts are the sizer's from the script's targets (W104); it warns of nothing, and says so.
    assert output[:2] == ["sizer: no warning", "1080 rack slots, 4 lines, 6 docks, vehicles {'A': 6, 'B': 8, 'C': 8}"]
    assert all(line in page for line in output[:2]), "the page shows the lines that do not depend on the draws"
    assert re.fullmatch(r"t = 39600 s; \d+ orders due, \d+ completed", output[2])
    assert [line.split(" ")[0] for line in output[3:6]] == ["late", "yard", "rack"]
    assert [line.split(":")[0] for line in output[6:]] == ["fleet A", "fleet B", "fleet C"]
    assert scope["report"].warnings == ()
    controller = scope["controller"]
    names = {
        "area_assignment": "AssignAtRetrievalStart",
        "storage": "RandomNearestSlot",
        "retrieval": "FifoPallet",
        "missions_ab": "OldestRequestNearestVehicle",
        "missions_c": "ByAssignmentNearestVehicle",
        "rest": "NearestParking",
        "charging": "EnergyAware",
        "traffic": "StandardTrafficPolicy",
        "routing": "ShortestDistanceRouter",
    }
    # EnergyAware by its registry name is a subclass that derives its reserve from the plant (W97).
    assert {
        slot: next(c.__name__ for c in type(getattr(controller, slot)).__mro__ if not c.__name__.startswith("_"))
        for slot in names
    } == names
    # The reference set by name: margin_factor 1 and no margin in seconds (W103, W111).
    assert (controller.area_assignment.margin_factor, controller.area_assignment.margin) == (1, 0)
    assert scope["config"].energy.battery == "active"
    assert list(tmp_path.iterdir()) == [], "the script writes no file"


@pytest.mark.timeout(300)
def test_the_realistic_plant_says_when_a_kpi_is_absent(capsys: pytest.CaptureFixture[str]) -> None:
    """The script's block with a window of one hour after a warm-up of one hour: no order is due before 6 h (an
    appointment 5 to 6 h after the order, then an hour to load) and no truck arrives before 5 h, whatever the draws, so
    the late share and the yard wait are absent and the script says so instead of printing a number."""
    (block,) = realistic_blocks()
    for line, short in (("HOURS = 4  #", "HOURS = 1  #"), ("warm_up=7 * 3600", "warm_up=3600")):
        assert block.count(line) == 1, f"the script's line {line!r} changed: update this test"
        block = block.replace(line, short)
    exec(compile(block, "intralogistics.md:plant-realistic", "exec"), {"__name__": "__main__"})
    output = capsys.readouterr().out.splitlines()
    assert output[2] == "t = 7200 s; 0 orders due, 0 completed"
    assert output[3] == "late share: no order due in the window was completed"
    assert output[4] == "yard wait: no truck left the yard in the window"
    assert output[5].startswith("rack occupancy ")


def test_the_realistic_plants_recording_block_is_the_script_with_three_lines_added() -> None:
    """The page's block that records the run for Studio is the script's four lines from
    ``env = plant_environment(config)`` to ``plant.run()``, with the import, the ``TraceRecorder`` before the build and
    ``env.close()`` after the run."""
    (block,) = [
        b for b in PLAIN_BLOCK.findall(REALISTIC_PAGE.read_text(encoding="utf-8")) if "plant_realistic.simtrace" in b
    ]
    added = ("from simulatte import TraceRecorder", 'TraceRecorder(env, "plant_realistic.simtrace"', "env.close()")
    lines = [line for line in block.splitlines() if line.strip()]
    assert [line for line in lines if line.startswith(added)] == [lines[0], lines[2], lines[-1]]
    kept = [line for line in lines if not line.startswith(added)]
    script = (EXAMPLES / "plant_realistic.py").read_text(encoding="utf-8").splitlines()
    start = script.index("env = plant_environment(config)")
    assert kept == script[start : start + 4] and kept[-1] == "plant.run()"


def test_the_realistic_plant_prints_the_sizers_warnings_in_full(capsys: pytest.CaptureFixture[str]) -> None:
    """The script's block up to the sizer, with the lines' target of 1: the sizer counts 3 lines at a nominal 0.94 and
    warns (S-42), and the script prints the warning's text, not only its rule, path and value."""
    (block,) = realistic_blocks()
    assert block.count("LINE_TARGET = 0.85\n") == 1 and block.count("config = report.config\n") == 1
    prefix = block.replace("LINE_TARGET = 0.85\n", "LINE_TARGET = 1\n").split("config = report.config\n")[0]
    exec(compile(prefix, "intralogistics.md:plant-realistic", "exec"), {"__name__": "__main__"})
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("sizer, warning: utilizations.lines = ")
    assert "the nominal utilisation of" in line and line.endswith("[S-42]")


# The plant tutorial: its code excerpts are slices of the two example scripts it is written around, and the files it
# tells the reader to write run as written.
TUTORIAL = ROOT / "docs" / "tutorials" / "plant-warehouse.md"
TUTORIAL_SCRIPTS = ("plant_reference.py", "plant_user_policy.py")
FENCE = re.compile(r"```(\w+)\n(.*?)\n```", re.DOTALL)
FILE_HEADER = re.compile(r"# file: (\S+)\n")


def is_slice(excerpt: str, script: str) -> bool:
    """Whether `excerpt` is a run of consecutive lines of `script`, as written once the common indent of both is
    removed (an excerpt of a function's body is shown at the left margin)."""
    wanted = textwrap.dedent(excerpt).splitlines()
    lines = script.splitlines()
    return any(
        textwrap.dedent("\n".join(lines[start : start + len(wanted)])).splitlines() == wanted
        for start in range(len(lines) - len(wanted) + 1)
    )


def tutorial_files() -> dict[str, str]:
    """The files that the tutorial has its reader write: a python or toml block whose first line is ``# file: NAME``,
    and the experiment's json."""
    files: dict[str, str] = {}
    for language, text in FENCE.findall(TUTORIAL.read_text(encoding="utf-8")):
        header = FILE_HEADER.match(text)
        if language in ("python", "toml") and header is not None:
            files[header.group(1)] = text + "\n"
        elif language == "json" and '"model": "model.py:build"' in text:
            files["plant.experiment.json"] = text + "\n"
    return files


def test_the_plant_tutorials_excerpts_are_slices_of_its_two_scripts() -> None:
    scripts = [(EXAMPLES / name).read_text(encoding="utf-8") for name in TUTORIAL_SCRIPTS]
    excerpts = [
        text
        for language, text in FENCE.findall(TUTORIAL.read_text(encoding="utf-8"))
        if language == "python" and FILE_HEADER.match(text) is None
    ]
    assert len(excerpts) == 10, "the tutorial's excerpts changed: check each against its script, then change the count"
    for text in excerpts:
        assert any(is_slice(text, script) for script in scripts), f"not a slice of either script:\n{text}"
    assert sorted(tutorial_files()) == [
        "composer.py",
        "make_plant_json.py",
        "model.py",
        "plant.experiment.json",
        "pyproject.toml",
        "record_plant.py",
    ]


@pytest.mark.timeout(600)
def test_the_plant_tutorials_files_run_as_the_tutorial_says(tmp_path: Path) -> None:
    """The tutorial's last two steps in a directory of their own: the composer script prints what the tutorial prints,
    the input file is written, and the experiment runs its 30 replications of three retrieval policies to the end."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.execution.store import RunStore
    from simulatte.experiments import run
    from simulatte.experiments.results import ExperimentReport

    root = tmp_path / "plant-tutorial"
    root.mkdir()
    for name in TUTORIAL_SCRIPTS:
        shutil.copyfile(EXAMPLES / name, root / name)
    for name, text in tutorial_files().items():
        (root / name).write_text(text, encoding="utf-8")

    def script(name: str) -> str:
        done = subprocess.run([sys.executable, name], cwd=root, capture_output=True, text=True, check=True, timeout=300)
        return done.stdout

    composer = script("composer.py").splitlines()
    shown = TUTORIAL.read_text(encoding="utf-8")
    assert composer[1:] == ["Same issue times: True", "Same appointments: True", "Orders of one SKU in the run: True"]
    assert all(line in shown for line in composer[1:]), "the tutorial shows the output of the composer script"
    assert script("make_plant_json.py") == "plant.json written\n"
    assert script("record_plant.py") == "full completed True\n"
    assert (root / "plant.simtrace").is_file()

    experiment = json.loads((root / "plant.experiment.json").read_text(encoding="utf-8"))
    summary = run(root / "plant.experiment.json", project=root, slots=SlotConfig(local=2), timeout=500)
    assert summary["status"] == "completed"
    labels = [f"{item['label']}/base" for item in experiment["configurations"]["explicit"]]
    assert [item["label"] for item in summary["configurations"]] == labels
    with RunStore.open(root / ".simulatte") as store:
        report = ExperimentReport(store, summary["run_id"])
        assert report.missing() == []
        paired = report.paired("FifoPallet/base", 0.95)
        # W91: at each replication index the three configurations faced one demand, as the results show.
        hashes: dict[int, set[str]] = {}
        for (_, index), files in store.replication_artifacts(summary["run_id"]).items():  # the guide's check
            hashes.setdefault(index, set()).add(files["demand-trace.jsonl"])
        assert sorted(hashes) == list(range(10)) and all(len(found) == 1 for found in hashes.values())
    rows = {(row.label, row.kpi): row for row in paired}
    for label in ("NearestPallet/base", "LowestLevelPallet/base"):
        for kpi in experiment["kpis"]:
            assert rows[label, kpi].paired.n == 10


# The entry path: the home page and the Quickstart. Every block that prints is followed by a `text` block with its
# output, and the two are compared, so the pages cannot show an output that the code no longer gives.
HOME = ROOT / "docs" / "index.md"
QUICKSTART = ROOT / "docs" / "introduction" / "quickstart.md"
SHOWN = re.compile(
    r"```python( \{ \.run \})?\n((?:(?!```).)*?)\n```\n(?:\n[^`\n][^\n]*\n)?\n```text\n(.*?\n)```", re.DOTALL
)
ENTRY_RUN_BLOCKS = {HOME: 1, QUICKSTART: 3}


def shown_blocks(page: Path) -> list[tuple[bool, str, str]]:
    """The blocks of `page` that show their output: whether it has a Run button, the code and the output."""
    return [(bool(run), code, output) for run, code, output in SHOWN.findall(page.read_text(encoding="utf-8"))]


@pytest.mark.parametrize("page", ENTRY_RUN_BLOCKS, ids=lambda page: page.name)
def test_the_entry_pages_run_blocks_print_the_output_they_show(page: Path, capsys: pytest.CaptureFixture[str]) -> None:
    count = ENTRY_RUN_BLOCKS[page]
    assert len(RUN_BLOCK.findall(page.read_text(encoding="utf-8"))) == count, (
        f"{page.name}: expected {count} run blocks"
    )
    blocks = [(code, output) for run, code, output in shown_blocks(page) if run]
    assert len(blocks) == count, f"{page.name}: every run block shows its output"
    for index, (code, output) in enumerate(blocks):
        exec(compile(code, f"{page.name}:block-{index + 1}", "exec"), {"__name__": "__main__"})
        assert capsys.readouterr().out == output, f"{page.name}: block {index + 1} no longer prints what the page shows"


# The intralogistics explanation, how-to and reference pages: every block that shows its output prints it, with a Run
# button or without one, and every run block shows its output. The counts are the escape guard.
INTRALOGISTICS = ROOT / "docs" / "intralogistics"
INTRALOGISTICS_RUN_BLOCKS = {
    "explanation/decision-round.md": 1,
    "explanation/layouts.md": 1,
    "explanation/pallets-holders-missions.md": 1,
    "explanation/traffic.md": 1,
    "how-to/declare-a-network.md": 3,
    "reference/decisions-and-rules.md": 1,
    "reference/fleet-and-missions.md": 2,
    "reference/holders.md": 1,
    "reference/layout-files.md": 3,
    "reference/network-declarations.md": 1,
}


@pytest.mark.parametrize("name", INTRALOGISTICS_RUN_BLOCKS)
def test_the_intralogistics_pages_blocks_print_the_output_they_show(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    page = INTRALOGISTICS / name
    count = INTRALOGISTICS_RUN_BLOCKS[name]
    assert len(RUN_BLOCK.findall(page.read_text(encoding="utf-8"))) == count, f"{name}: expected {count} run blocks"
    blocks = shown_blocks(page)
    assert sum(run for run, _, _ in blocks) == count, f"{name}: every run block shows its output"
    for index, (_, code, output) in enumerate(blocks):
        exec(compile(code, f"{name}:block-{index + 1}", "exec"), {"__name__": "__main__"})
        assert capsys.readouterr().out == output, f"{name}: block {index + 1} no longer prints what the page shows"


def test_the_quickstarts_recording_step_runs_and_writes_its_trace(tmp_path: Path) -> None:
    from simulatte.trace import Trace

    ((code, output),) = [(code, output) for run, code, output in shown_blocks(QUICKSTART) if not run]
    assert 'TraceRecorder(env, "shop.simtrace")' in code
    (tmp_path / "shop.py").write_text(code + "\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "shop.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=300
    )
    assert done.stdout == output, "the page shows the script's output"
    recorded = Trace.open(tmp_path / "shop.simtrace")
    recorded.check()
    assert recorded.verify()


def test_the_citations_give_the_version_of_the_release() -> None:
    cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    (version,) = re.findall(r'^version: "([^"]+)"$', cff, re.MULTILINE)
    for page in (HOME, ROOT / "README.md"):
        assert re.findall(r"version = \{([^}]+)\}", page.read_text(encoding="utf-8")) == [version], page.name
