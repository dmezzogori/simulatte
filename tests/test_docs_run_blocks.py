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
FLEET_LAYER_GUIDES = {"pallets-and-missions.md": 4, "decisions.md": 2, "plant.md": 6}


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


# The examples page's realistic plant is `examples/plant_realistic.py`, a plain `python` block (its run takes about 30 s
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
    # The counts are the sizer's from the script's targets (W104); it warns of nothing, so no line of the sizer's.
    assert output[0] == "1080 rack slots, 4 lines, 7 docks, vehicles {'A': 7, 'B': 10, 'C': 10}"
    assert output[0] in page, "the page shows the line that does not depend on the draws"
    assert re.fullmatch(r"t = 32400 s; \d+ orders due, \d+ completed", output[1])
    assert [line.split(" ")[0] for line in output[2:5]] == ["late", "yard", "rack"]
    assert [line.split(":")[0] for line in output[5:]] == ["fleet A", "fleet B", "fleet C"]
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
    assert controller.area_assignment.margin == 900
    assert scope["config"].energy.battery == "active"
    assert list(tmp_path.iterdir()) == [], "the script writes no file"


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


INSTALLATION = ROOT / "docs" / "introduction" / "installation.md"


def test_the_installation_pages_record_script_runs_and_writes_its_trace(tmp_path: Path) -> None:
    from simulatte.trace import Trace

    (block,) = [
        block
        for block in PLAIN_BLOCK.findall(INSTALLATION.read_text(encoding="utf-8"))
        if 'TraceRecorder(env, "run.simtrace")' in block
    ]
    (tmp_path / "record.py").write_text(block + "\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "record.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=120
    )
    assert done.stdout == "full completed True\n", "the page's comment shows the script's output"
    trace = tmp_path / "run.simtrace"
    assert trace.is_file()
    recorded = Trace.open(trace)
    recorded.check()
    assert recorded.verify()
