"""What the plant's how-to pages (``docs/plant/how-to/``) say and show outside their executed blocks, read from the
pages and run: the rest slot that moves the vehicles that have charged, the battery that is too small, free flow with
``StayInPlace``, and the experiment project, whose files are the page's. The policies of the runs are those of
``examples/plant_warehouse.py``, which its example page shows."""

from __future__ import annotations

import json
import re
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from simulatte.failures import RunFailure
from simulatte.intralogistics import NearestParking, Send, ShortestDistanceRouter, StayInPlace, ThresholdThenFull
from simulatte.intralogistics import WaitOnly
from simulatte.intralogistics.plant import REST_TRIGGERS, PlantController, build_plant, plant_environment

ROOT = Path(__file__).resolve().parents[3]
HOW_TO = ROOT / "docs" / "plant" / "how-to"
BATTERIES = HOW_TO / "batteries-and-charging.md"
EXPERIMENT = HOW_TO / "run-an-experiment.md"
FENCE = re.compile(r"```(\w+)(?: \{ \.run \})?\n(.*?)\n```", re.DOTALL)


def block(page: Path, language: str, marker: str) -> str:
    """The fenced block of `language` in `page` that holds `marker`."""
    found = [
        text for lang, text in FENCE.findall(page.read_text(encoding="utf-8")) if lang == language and marker in text
    ]
    assert len(found) == 1, f"{page.name}: {len(found)} {language} blocks hold {marker!r}"
    return found[0]


@pytest.fixture(scope="module")
def example() -> dict:
    """The names of ``examples/plant_warehouse.py``: its configuration, its five orders and its five policies."""
    return runpy.run_path(str(ROOT / "examples" / "plant_warehouse.py"), run_name="__headless__")


def run_plant(example: dict, config, rest) -> dict:
    """One run of the example's policies with `rest`; the scalars of the plant's KPIs and what ended the run."""
    controller = PlantController(
        area_assignment=example["AssignWhenReleasable"](),
        storage=example["NearestSlots"](),
        retrieval=example["OldestPallets"](),
        missions_ab=example["StoreThenRetrieve"](),
        missions_c=example["LoadNextPallet"](),
        rest=rest,
        charging=ThresholdThenFull() if config.energy.battery == "active" else None,
        traffic=WaitOnly(),
        routing=ShortestDistanceRouter(),
    )
    plant = build_plant(plant_environment(config), config, controller=controller, demand=example["five_orders"]())
    collectors = plant.attach_kpis()
    ended = None
    try:
        plant.run()
    except RunFailure as error:
        ended = error
    return {**collectors.plant.scalars(), "ended": ended}


def park_idle_and_charged() -> object:
    """The rest slot that the batteries page shows."""
    scope: dict = {"__name__": "how_to"}
    exec(compile(block(BATTERIES, "python", "class ParkIdleAndCharged"), BATTERIES.name, "exec"), scope)
    return scope["ParkIdleAndCharged"]()


ENERGY = {"energy.battery": "active", "energy.consumption_by_meter": 0.0001, "energy.charging_rate": 0.001}


def test_the_pages_rest_slot_moves_the_vehicles_that_have_charged(example: dict) -> None:
    """A rest slot that sends only ``view.idle_vehicles()`` to parking leaves charged vehicles on their stations, and
    the page's slot moves them: the small reference plant, five orders, a battery of 0.05 kWh."""
    battery = example["sr01"]().with_overrides({**ENERGY, "energy.E_max": 0.05})

    class ParkIdle:
        listens = REST_TRIGGERS

        def decide(self, view):
            for fleet in view.fleets():
                areas = view.parking(fleet)
                for agv in view.idle_vehicles(fleet):
                    if not any(view.node(agv) == area.node for area in areas):
                        for area in areas:
                            if view.parking_free(area):
                                return Send(agv, area, "rest")
            return None

    naive = run_plant(example, battery, ParkIdle())
    slot = run_plant(example, battery, park_idle_and_charged())
    assert (naive["ended"], slot["ended"]) == (None, None)
    assert (naive["coordinator/orders_due_completed"], slot["coordinator/orders_due_completed"]) == (1.0, 2.0)
    assert slot["coordinator/orders_due"] == 2.0


def test_the_battery_of_0_02_kwh_fails_and_the_one_of_0_03_does_not(example: dict) -> None:
    """What the batteries page warns of: ``ThresholdThenFull(0.2)`` does not protect a battery that is small for one
    mission."""
    config = example["sr01"]()
    small = run_plant(example, config.with_overrides({**ENERGY, "energy.E_max": 0.02}), park_idle_and_charged())
    large = run_plant(example, config.with_overrides({**ENERGY, "energy.E_max": 0.03}), park_idle_and_charged())
    assert small["ended"] is not None and small["ended"].kind == "battery_depleted"
    assert large["ended"] is None


def test_free_flow_with_stay_in_place_stops_the_whole_plant_silently(
    example: dict, recwarn: pytest.WarningsRecorder
) -> None:
    """The standstill of the standstill page, with the example's policies: 24 A missions, no B or C mission, no order
    completed, no failure and no warning."""
    free = example["sr01"]().with_overrides({"network.congestion": False})
    stopped = run_plant(example, free, StayInPlace())
    assert stopped["ended"] is None and not recwarn.list
    assert [stopped[f"coordinator/{kind}_missions"] for kind in "abc"] == [24.0, 0.0, 0.0]
    assert (stopped["coordinator/orders_due_completed"], stopped["coordinator/orders_due"]) == (0.0, 2.0)
    parked = run_plant(example, free, NearestParking())
    assert parked["coordinator/orders_due_completed"] == 2.0


def write_project(root: Path, *, include: bool = True) -> None:
    """The files of the experiment page in `root`, a Git project whose files are all untracked."""
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for name in ("make_config.py", "model.py", "study.py"):
        (root / name).write_text(block(EXPERIMENT, "python", f"# file: {name}") + "\n", encoding="utf-8")
    pyproject = block(EXPERIMENT, "toml", "# file: pyproject.toml") + "\n"
    if not include:
        pyproject = pyproject[: pyproject.index("[tool.simulatte.bundle]")]
    (root / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    experiment = block(EXPERIMENT, "json", '"model": "model.py:build"') + "\n"
    (root / "battery.experiment.json").write_text(experiment, encoding="utf-8")


@pytest.mark.timeout(300)
def test_the_experiment_project_of_the_page_runs_from_an_untracked_git_project(tmp_path: Path) -> None:
    """The five files of the page's experiment, in a Git project whose files are all untracked (what ``uv init``
    makes), run through the experiments API: two configurations complete, the 0.02 kWh battery fails every replication
    with ``battery_depleted``, and the page's Python program then prints what the page shows."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.execution.store import RunStore
    from simulatte.experiments import run
    from simulatte.experiments.results import ExperimentReport

    root = tmp_path / "plantstudy"
    write_project(root)

    def script(name: str) -> str:
        done = subprocess.run([sys.executable, name], cwd=root, capture_output=True, text=True, check=True, timeout=240)
        return done.stdout

    assert script("make_config.py") == "plant.json written\n"
    summary = run(root / "battery.experiment.json", project=root, slots=SlotConfig(local=2), timeout=240)
    counts = {item["label"]: item["counts"] for item in summary["configurations"]}
    assert summary["status"] == "completed"
    assert [
        (counts[name]["succeeded"], counts[name]["failed"])
        for name in ("0.5 kWh/base", "0.06 kWh/base", "0.02 kWh/base")
    ] == [(5, 0), (5, 0), (0, 5)]
    with RunStore.open(root / ".simulatte") as store:
        report = ExperimentReport(store, summary["run_id"])
        assert report.failures() == {"battery_depleted": 5}
        assert len(report.missing()) == 5
        document = report.to_dict(0.95)
    assert document["configurations"][2]["label"] == "0.02 kWh/base"
    assert json.dumps(document)  # plain data
    # The same experiment from Python is the same run: nothing is executed again, and the page shows its output.
    assert f"```text\n{script('study.py')}```" in EXPERIMENT.read_text(encoding="utf-8")


@pytest.mark.timeout(240)  # measured: 0.3 s with its run, which is bounded by 60 s
def test_without_include_an_untracked_model_is_not_captured(tmp_path: Path) -> None:
    """The page's warning: in a Git project a model that is untracked and not in ``include`` is not part of the
    snapshot."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.experiments import run

    root = tmp_path / "plantstudy"
    write_project(root, include=False)
    with pytest.raises(ValueError, match="missing from source membership"):
        run(root / "battery.experiment.json", project=root, slots=SlotConfig(local=1), timeout=60)
