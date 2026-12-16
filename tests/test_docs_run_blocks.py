from __future__ import annotations

import re
import runpy
import shutil
import subprocess
import sys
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


# The former examples page embeds no script any more: each example has a page of its own, checked below.
INTRALOGISTICS_BLOCKS: list[str] = [
]


def test_intralogistics_run_blocks_match_example_files() -> None:
    doc = (DOCS / "intralogistics.md").read_text(encoding="utf-8")
    blocks = [block for block in RUN_BLOCK.findall(doc) if "simulatte.intralogistics.plant" not in block]
    # The exact count is the escape guard: adding/removing an embedded block forces a test update.
    assert len(blocks) == len(INTRALOGISTICS_BLOCKS), (
        f"intralogistics.md: expected {len(INTRALOGISTICS_BLOCKS)} run blocks, found {len(blocks)}"
    )
    for block, script_name in zip(blocks, INTRALOGISTICS_BLOCKS, strict=True):
        script = (EXAMPLES / script_name).read_text(encoding="utf-8")
        assert block.strip("\n") == script.strip("\n"), f"intralogistics.md block has drifted from {script_name}"


# The earlier guides of the fleet layer and of the plant are redirect stubs now: their blocks are in the pages of the
# intralogistics and plant sections, which have tests of their own below.
FLEET_LAYER_GUIDES: dict[str, int] = {}


def test_the_run_blocks_of_the_fleet_layer_guides_execute() -> None:
    for name, count in FLEET_LAYER_GUIDES.items():
        guide = (ROOT / "docs" / "guides" / name).read_text(encoding="utf-8")
        blocks = RUN_BLOCK.findall(guide)
        assert len(blocks) == count, f"{name}: expected {count} run blocks, found {len(blocks)}"
        for index, block in enumerate(blocks):
            exec(compile(block, f"{name}:block-{index + 1}", "exec"), {"__name__": "__main__"})


# The plant overview's first plant and the plant mini example page are `examples/plant_mini.py`, written as plain
# `python` blocks: the script records a trace, which needs the thread that the browser's Python cannot start, so neither
# block has a Run button. Both are equal to the file, and the overview's block runs here in a directory of its own.
PLAIN_BLOCK = re.compile(r"```python\n(.*?)\n```", re.DOTALL)
PLANT = ROOT / "docs" / "plant"
MINI_PAGES = (PLANT / "index.md", PLANT / "examples" / "plant-mini.md")


def mini_blocks(page: Path) -> list[str]:
    return [block for block in PLAIN_BLOCK.findall(page.read_text(encoding="utf-8")) if block.startswith('"""A mini')]


def test_the_plant_mini_example_is_equal_in_the_overview_and_on_its_example_page() -> None:
    script = (EXAMPLES / "plant_mini.py").read_text(encoding="utf-8")
    for page in MINI_PAGES:
        blocks = mini_blocks(page)
        assert len(blocks) == 1, f"{page.name}: expected one plant mini block, found {len(blocks)}"
        assert blocks[0].strip("\n") == script.strip("\n"), f"{page.name}: the block has drifted from plant_mini.py"


def test_the_plant_overviews_first_plant_runs_and_records_its_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from simulatte.trace import Trace

    (block,) = mini_blocks(MINI_PAGES[0])
    monkeypatch.chdir(tmp_path)
    exec(compile(block, "plant/index.md:a-first-plant", "exec"), {"__name__": "__main__"})
    output = capsys.readouterr().out.splitlines()
    assert re.fullmatch(r"t = 10800 s; \d+ orders issued, \d+ completed", output[0])
    assert re.fullmatch(r"orders_due_completed \d+ of \d+ due in the window, orders_completed \d+", output[1])
    assert output[2].startswith("late share ")
    assert [line.split(":")[0] for line in output[3:]] == ["fleet A", "fleet B", "fleet C"]
    # The orders come at a fixed interval, so the output that both pages show is the script's, line for line.
    for page in MINI_PAGES:
        shown = page.read_text(encoding="utf-8").splitlines()
        assert all(line in shown for line in output), f"{page.name} shows the output of the script"
    trace = tmp_path / "plant_mini.simtrace"
    assert trace.is_file(), "the script writes its trace to the current directory"
    recorded = Trace.open(trace)
    recorded.check()
    assert recorded.verify()


# The realistic plant's example page shows `examples/plant_realistic.py` in a plain `python` block (its run takes about
# half a minute, too long for a Run button). Its orders are drawn, so the numbers it prints can differ across platforms:
# the test compares only what does not depend on the draws, the plant's counts (and that the sizer warns of nothing).
REALISTIC_PAGE = PLANT / "examples" / "plant-realistic.md"


def realistic_blocks() -> list[str]:
    return [
        block
        for block in PLAIN_BLOCK.findall(REALISTIC_PAGE.read_text(encoding="utf-8"))
        if block.startswith('"""A realistic')
    ]


def test_the_realistic_plant_example_is_equal_on_its_page() -> None:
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
    exec(compile(block, "plant-realistic.md", "exec"), scope)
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
    exec(compile(block, "plant-realistic.md", "exec"), {"__name__": "__main__"})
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
    exec(compile(prefix, "plant-realistic.md", "exec"), {"__name__": "__main__"})
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith("sizer, warning: utilizations.lines = ")
    assert "the nominal utilisation of" in line and line.endswith("[S-42]")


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


# The plant's example pages that run in the browser: each has one { .run } block, equal to its script. The script of
# the first prints nothing that depends on a draw, so its page's output is compared too.
PLANT_EXAMPLES = {
    "plant-warehouse.md": "plant_warehouse.py",
    "plant-reference.md": "plant_reference.py",
    "plant-user-policy.md": "plant_user_policy.py",
}


@pytest.mark.parametrize("page", PLANT_EXAMPLES)
def test_the_plant_example_pages_show_their_scripts(page: str) -> None:
    blocks = RUN_BLOCK.findall((PLANT / "examples" / page).read_text(encoding="utf-8"))
    assert len(blocks) == 1, f"{page}: expected one run block, found {len(blocks)}"
    script = (EXAMPLES / PLANT_EXAMPLES[page]).read_text(encoding="utf-8")
    assert blocks[0].strip("\n") == script.strip("\n"), f"{page}: the block has drifted from {PLANT_EXAMPLES[page]}"


def test_the_plant_warehouse_example_page_shows_the_scripts_output() -> None:
    page = (PLANT / "examples" / "plant-warehouse.md").read_text(encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(EXAMPLES / "plant_warehouse.py")], capture_output=True, text=True, check=True, timeout=300
    )
    assert f"```text\n{done.stdout}```" in page, "the page shows the output of the script"


# The plant tutorial and the plant how-tos: every { .run } block is a complete program followed by the output it
# prints, and the two are compared, as for the entry pages. The counts are the escape guard.
PLANT_RUN_BLOCKS = {
    PLANT / "tutorial.md": 4,
    PLANT / "how-to" / "write-a-decision-slot.md": 1,
    PLANT / "how-to" / "size-a-plant.md": 1,
    PLANT / "how-to" / "batteries-and-charging.md": 1,
    PLANT / "how-to" / "detect-a-standstill.md": 1,
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("page", PLANT_RUN_BLOCKS, ids=lambda page: page.name)
def test_the_plant_pages_run_blocks_print_the_output_they_show(page: Path, capsys: pytest.CaptureFixture[str]) -> None:
    count = PLANT_RUN_BLOCKS[page]
    assert len(RUN_BLOCK.findall(page.read_text(encoding="utf-8"))) == count, f"{page.name}: expected {count} blocks"
    blocks = [(code, output) for run, code, output in shown_blocks(page) if run]
    assert len(blocks) == count, f"{page.name}: every run block shows its output"
    for index, (code, output) in enumerate(blocks):
        exec(compile(code, f"{page.name}:block-{index + 1}", "exec"), {"__name__": "__main__"})
        assert capsys.readouterr().out == output, f"{page.name}: block {index + 1} no longer prints what the page shows"


def test_the_demand_how_tos_program_records_and_replays_a_trace(tmp_path: Path) -> None:
    """The program writes a file, so it is a plain block, run here as a script in a directory of its own."""
    from simulatte.intralogistics.plant import DemandTrace

    page = PLANT / "how-to" / "demand-and-traces.md"
    ((code, output),) = [(code, output) for run, code, output in shown_blocks(page) if not run]
    (tmp_path / "demand.py").write_text(code + "\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "demand.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=300
    )
    assert done.stdout == output, "the page shows the script's output"
    assert len(DemandTrace.read(tmp_path / "demand-trace.jsonl").orders) == 12


FENCE = re.compile(r"```(\w+)\n(.*?)\n```", re.DOTALL)
FILE_HEADER = re.compile(r"# file: (\S+)\n")


def page_files(page: Path, experiment: str) -> dict[str, str]:
    """The files that a page has its reader write: a python or toml block whose first line is ``# file: NAME``, and the
    experiment's json, saved as `experiment`."""
    files: dict[str, str] = {}
    for language, text in FENCE.findall(page.read_text(encoding="utf-8")):
        header = FILE_HEADER.match(text)
        if language in ("python", "toml") and header is not None:
            files[header.group(1)] = text + "\n"
        elif language == "json" and '"model": "model.py:build"' in text:
            files[experiment] = text + "\n"
    return files


@pytest.mark.timeout(600)
def test_the_plant_tutorials_experiment_runs_and_separates_the_two_policies(tmp_path: Path) -> None:
    """The tutorial's last step in a directory of its own: the three files the reader writes run 20 replications, the
    two configurations face one demand at each index, and the paired difference reads as the page says."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.execution.store import RunStore
    from simulatte.experiments import run
    from simulatte.experiments.results import ExperimentReport

    files = page_files(PLANT / "tutorial.md", "retrieval.experiment.json")
    assert sorted(files) == ["model.py", "pyproject.toml", "retrieval.experiment.json"]
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")

    summary = run(tmp_path / "retrieval.experiment.json", project=tmp_path, slots=SlotConfig(local=2), timeout=500)
    assert summary["status"] == "completed"
    assert [item["label"] for item in summary["configurations"]] == ["FifoPallet/base", "LowestThenNearest/base"]
    with RunStore.open(tmp_path / ".simulatte") as store:
        report = ExperimentReport(store, summary["run_id"])
        assert report.missing() == []
        rows = {row.kpi: row.paired for row in report.paired("FifoPallet/base", 0.95)}
        hashes: dict[int, set[str]] = {}
        for (_, index), published in store.replication_artifacts(summary["run_id"]).items():
            hashes.setdefault(index, set()).add(published["demand-trace.jsonl"])
    assert sorted(hashes) == list(range(10)) and all(len(found) == 1 for found in hashes.values())
    assert sorted(rows) == [
        "coordinator/b_mission_time_mean",
        "coordinator/dock_stay_mean",
        "coordinator/orders_due_completed",
    ]
    assert all(row.n == 10 for row in rows.values())
    # What the page reads in the table: shorter B missions, no difference at the dock, the same orders completed.
    shorter, dock, orders = (
        rows[f"coordinator/{name}"].estimate
        for name in ("b_mission_time_mean", "dock_stay_mean", "orders_due_completed")
    )
    assert shorter.upper < 0
    assert dock.lower < 0 < dock.upper
    assert orders.state == "degenerate" and orders.mean == 0


# The plant's reference pages: every { .run } block executes and prints what the `text` block after it shows. The
# outputs hold no draw that a platform can move in the digits printed. The counts are the escape guard.
PLANT_REFERENCE = ROOT / "docs" / "plant" / "reference"
PLANT_REFERENCE_BLOCKS = {
    "configuration.md": 1,
    "sizing.md": 1,
    "geometry.md": 1,
    "view.md": 1,
    "policies.md": 1,
    "demand.md": 3,
    "failures.md": 1,
}
RUN_BLOCK_WITH_OUTPUT = re.compile(r"```python \{ \.run \}\n(.*?)\n```\n\n```text\n(.*?)\n```", re.DOTALL)


@pytest.mark.parametrize("name", sorted(PLANT_REFERENCE_BLOCKS))
def test_the_run_blocks_of_the_plant_reference_print_what_the_page_shows(
    name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    page = (PLANT_REFERENCE / name).read_text(encoding="utf-8")
    assert len(RUN_BLOCK.findall(page)) == PLANT_REFERENCE_BLOCKS[name], f"{name}: the number of run blocks changed"
    blocks = RUN_BLOCK_WITH_OUTPUT.findall(page)
    assert len(blocks) == PLANT_REFERENCE_BLOCKS[name], f"{name}: a run block has no `text` block after it"
    for index, (block, shown) in enumerate(blocks):
        exec(compile(block, f"{name}:block-{index + 1}", "exec"), {"__name__": "__main__"})
        assert capsys.readouterr().out.rstrip("\n") == shown, f"{name}: block {index + 1} prints something else"


def test_no_other_plant_reference_page_has_a_run_block() -> None:
    for page in sorted(PLANT_REFERENCE.glob("*.md")):
        if page.name not in PLANT_REFERENCE_BLOCKS:
            assert not RUN_BLOCK.findall(page.read_text(encoding="utf-8")), f"{page.name}: add it to the table"


# The intralogistics overview, tutorial and how-tos. A block that prints is followed by a `text` block with its output,
# and the two are compared. The count of each page is its blocks with a Run button; a page's blocks without one write
# a file, so they run as scripts in a directory of their own.
INTRALOGISTICS = ROOT / "docs" / "intralogistics"
INTRALOGISTICS_RUN_BLOCKS = {
    "index.md": 1,
    "tutorial/network-and-buffers.md": 1,
    "tutorial/fleet-and-dispatch.md": 1,
    "tutorial/parking-and-rest.md": 1,
    "tutorial/your-own-dispatch-slot.md": 1,
    "tutorial/charging.md": 1,
    "tutorial/traffic-control.md": 1,
    "tutorial/kpis-and-recording.md": 0,
    "how-to/write-a-decision-slot.md": 1,
    "how-to/add-charging.md": 1,
    "how-to/enable-traffic-control.md": 1,
    "how-to/choose-a-router.md": 1,
    "how-to/read-fleet-and-traffic-kpis.md": 1,
    "how-to/diagnose-a-run-failure.md": 1,
    "how-to/use-the-holders.md": 1,
}


@pytest.mark.parametrize("name", INTRALOGISTICS_RUN_BLOCKS)
def test_the_intralogistics_pages_blocks_print_the_output_they_show(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    page = INTRALOGISTICS / name
    count = INTRALOGISTICS_RUN_BLOCKS[name]
    assert len(RUN_BLOCK.findall(page.read_text(encoding="utf-8"))) == count, f"{name}: expected {count} run blocks"
    shown = shown_blocks(page)
    assert len([code for run, code, _ in shown if run]) == count, f"{name}: every run block shows its output"
    assert shown, f"{name}: no block shows its output"
    for index, (run, code, output) in enumerate(shown):
        if run:
            exec(compile(code, f"{name}:block-{index + 1}", "exec"), {"__name__": "__main__"})
            printed = capsys.readouterr().out
        else:
            (tmp_path / "program.py").write_text(code + "\n", encoding="utf-8")
            done = subprocess.run(
                [sys.executable, "program.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=300
            )
            printed = done.stdout
        assert printed == output, f"{name}: block {index + 1} no longer prints what the page shows"


def test_the_tutorials_run_without_a_charging_slot_fails_as_the_page_shows(capsys: pytest.CaptureFixture[str]) -> None:
    """Step 5 has its reader delete the charging slot's line and run again: the battery empties and the run fails."""
    text = (INTRALOGISTICS / "tutorial" / "charging.md").read_text(encoding="utf-8")
    ((_, code, _),) = shown_blocks(INTRALOGISTICS / "tutorial" / "charging.md")
    (line,) = [line for line in code.splitlines() if line.strip().startswith("charging=ThresholdThenFull(")]
    assert f"`{line.strip().split('  #')[0]}`" in text, "the page names the line to delete"
    exec(compile(code.replace(line + "\n", ""), "charging.md:without-the-slot", "exec"), {"__name__": "__main__"})
    printed = capsys.readouterr().out
    assert printed.startswith("the run failed at t = ") and "battery_depleted" in printed
    assert f"```text\n{printed}```" in text, "the page shows the output of the failed run"


def test_the_tutorials_last_step_records_a_trace_that_verifies(tmp_path: Path) -> None:
    from simulatte.trace import Trace

    ((run, code, _),) = shown_blocks(INTRALOGISTICS / "tutorial" / "kpis-and-recording.md")
    assert not run and 'TraceRecorder(env, "agv.simtrace")' in code
    (tmp_path / "agv.py").write_text(code + "\n", encoding="utf-8")
    subprocess.run([sys.executable, "agv.py"], cwd=tmp_path, capture_output=True, text=True, check=True, timeout=300)
    recorded = Trace.open(tmp_path / "agv.simtrace")
    recorded.check()
    assert recorded.verify()


# The intralogistics example pages: each embeds its script whole in its one { .run } block and shows what the script
# prints. A script that plots is run with `main(plot=False)`.
INTRALOGISTICS_EXAMPLES = {
    "simple.md": "intralogistics_simple.py",
    "intermediate.md": "intralogistics_intermediate.py",
    "advanced.md": "intralogistics_advanced.py",
    "traffic.md": "intralogistics_traffic.py",
    "components.md": "intralogistics_components.py",
}


@pytest.mark.parametrize("name", INTRALOGISTICS_EXAMPLES)
def test_the_intralogistics_example_pages_embed_their_script_and_show_its_output(
    name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    page = (INTRALOGISTICS / "examples" / name).read_text(encoding="utf-8")
    script = (EXAMPLES / INTRALOGISTICS_EXAMPLES[name]).read_text(encoding="utf-8")
    (block,) = RUN_BLOCK.findall(page)
    assert block.strip("\n") == script.strip("\n"), (
        f"{name}: the block has drifted from {INTRALOGISTICS_EXAMPLES[name]}"
    )
    # The block is the script, so the script's file is run: its dataclasses need a module that `runpy` registers.
    main = runpy.run_path(str(EXAMPLES / INTRALOGISTICS_EXAMPLES[name]))["main"]
    main(plot=False) if "plot: bool" in block else main()
    printed = capsys.readouterr().out
    assert f"## The output\n\n```text\n{printed}```" in page, f"{name}: the page does not show what the script prints"
