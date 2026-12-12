"""The code that the plant guide (``docs/guides/plant.md``) shows outside its executed blocks, read from the guide and
run: the rest slot that moves the vehicles that have charged, free flow with ``StayInPlace``, and the experiment
project, whose files are the guide's. The pieces are cut out of the guide's own text, so a change to the guide that
breaks them fails here."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from simulatte.intralogistics import StayInPlace

ROOT = Path(__file__).resolve().parents[3]
GUIDE = (ROOT / "docs" / "guides" / "plant.md").read_text(encoding="utf-8")
FENCE = re.compile(r"```(\w+)(?: \{ \.run \})?\n(.*?)\n```", re.DOTALL)


def block(language: str, marker: str) -> str:
    """The guide's fenced block of `language` that holds `marker`."""
    found = [text for lang, text in FENCE.findall(GUIDE) if lang == language and marker in text]
    assert len(found) == 1, f"{len(found)} {language} blocks hold {marker!r}"
    return found[0]


FIRST_RUNS = block("python", "class AssignWhenReleasable")
IMPORTS = FIRST_RUNS[: FIRST_RUNS.index("vehicle = {")]
CONFIG = FIRST_RUNS[FIRST_RUNS.index("vehicle = {") : FIRST_RUNS.index("class AssignWhenReleasable")]
POLICIES = FIRST_RUNS[FIRST_RUNS.index("class AssignWhenReleasable") : FIRST_RUNS.index("def run(")]
FIVE_ORDERS = FIRST_RUNS[FIRST_RUNS.index("def five_orders") : FIRST_RUNS.index("class Listed")]


def namespace(*parts: str) -> dict:
    scope: dict = {"__name__": "guide"}
    exec(compile("\n".join(parts), "plant.md", "exec"), scope)
    return scope


def run_plant(scope: dict, config, rest) -> dict:
    """One run of the guide's controller with `rest`; the scalars of the plant's KPIs and what ended the run."""
    env = scope["plant_environment"](config)
    plant = scope["build_plant"](
        env, config, controller=scope["controller"](config, rest), demand=scope["five_orders"]()
    )
    collectors = plant.attach_kpis()
    ended = None
    try:
        plant.run()
    except scope["RunFailure"] as error:
        ended = error
    return {**collectors.plant.scalars(), "ended": ended}


@pytest.fixture(scope="module")
def guide() -> dict:
    return namespace(IMPORTS, CONFIG, POLICIES, FIVE_ORDERS)


def test_the_guides_rest_slot_moves_the_vehicles_that_have_charged(guide: dict) -> None:
    """D5: a rest slot that sends only ``view.idle_vehicles()`` to parking leaves charged vehicles on their stations,
    and the guide's slot moves them. The numbers are the guide's: SR-01, five orders, a battery of 0.05 kWh."""
    exec(compile(block("python", "class ParkIdleAndCharged"), "plant.md", "exec"), guide)
    battery = guide["config"].with_overrides(
        {
            "energy.battery": "active",
            "energy.E_max": 0.05,
            "energy.consumption_by_meter": 0.0001,
            "energy.charging_rate": 0.001,
        }
    )

    class ParkIdle:
        listens = guide["REST_TRIGGERS"]

        def decide(self, view):
            for fleet in view.fleets():
                areas = view.parking(fleet)
                for agv in view.idle_vehicles(fleet):
                    if not any(view.node(agv) == area.node for area in areas):
                        for area in areas:
                            if view.parking_free(area):
                                return guide["Send"](agv, area, "rest")
            return None

    naive = run_plant(guide, battery, ParkIdle())
    slot = run_plant(guide, battery, guide["ParkIdleAndCharged"]())
    assert (naive["ended"], slot["ended"]) == (None, None)
    assert (naive["coordinator/orders_due_completed"], slot["coordinator/orders_due_completed"]) == (1.0, 2.0)
    assert slot["coordinator/orders_due"] == 2.0


def test_the_battery_of_0_02_kwh_fails_and_the_one_of_0_03_does_not(guide: dict) -> None:
    """The behaviour the guide warns of: ``ThresholdThenFull(0.2)`` does not protect a battery that is small for one
    mission."""
    exec(compile(block("python", "class ParkIdleAndCharged"), "plant.md", "exec"), guide)
    energy = {"energy.battery": "active", "energy.consumption_by_meter": 0.0001, "energy.charging_rate": 0.001}
    small = run_plant(
        guide, guide["config"].with_overrides({**energy, "energy.E_max": 0.02}), guide["ParkIdleAndCharged"]()
    )
    large = run_plant(
        guide, guide["config"].with_overrides({**energy, "energy.E_max": 0.03}), guide["ParkIdleAndCharged"]()
    )
    assert small["ended"] is not None and small["ended"].kind == "battery_depleted"
    assert large["ended"] is None


def test_free_flow_with_stay_in_place_stops_the_whole_plant_silently(
    guide: dict, recwarn: pytest.WarningsRecorder
) -> None:
    """D10: 24 A missions, no B or C mission, no order completed, no failure and no warning."""
    free = guide["config"].with_overrides({"network.congestion": False})
    stopped = run_plant(guide, free, StayInPlace())
    assert stopped["ended"] is None and not recwarn.list
    assert [stopped[f"coordinator/{kind}_missions"] for kind in "abc"] == [24.0, 0.0, 0.0]
    assert (stopped["coordinator/orders_due_completed"], stopped["coordinator/orders_due"]) == (0.0, 2.0)
    parked = run_plant(guide, free, guide["NearestParking"]())
    assert parked["coordinator/orders_due_completed"] == 2.0


@pytest.mark.timeout(300)
def test_the_experiment_project_of_the_guide_runs_from_an_untracked_git_project(
    guide: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D2, D3, D4: the five files of the guide's experiment, in a Git project whose files are all untracked (what
    ``uv init`` makes), run through the experiments API: two configurations complete, the 0.02 kWh battery fails every
    replication with ``battery_depleted`` at the instant the guide gives."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.execution.store import RunStore
    from simulatte.experiments import run
    from simulatte.experiments.results import ExperimentReport

    root = tmp_path / "plantstudy"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "policies.py").write_text("\n".join([IMPORTS, POLICIES, FIVE_ORDERS]), encoding="utf-8")
    (root / "model.py").write_text(block("python", "# model.py"), encoding="utf-8")
    (root / "pyproject.toml").write_text(block("toml", "# pyproject.toml"), encoding="utf-8")
    (root / "plant.experiment.json").write_text(block("json", '"model": "model.py:build"'), encoding="utf-8")
    monkeypatch.chdir(root)
    writer = block("python", 'config.with_overrides(\n    {\n        "run.warm_up": 300')
    exec(compile(writer, "plant.md", "exec"), {"config": guide["config"]})

    summary = run(root / "plant.experiment.json", project=root, slots=SlotConfig(local=1), timeout=240)
    counts = {item["label"]: item["counts"] for item in summary["configurations"]}
    assert summary["status"] == "completed"
    assert [
        (counts[name]["succeeded"], counts[name]["failed"])
        for name in ("no battery/base", "0.5 kWh/base", "0.02 kWh/base")
    ] == [
        (3, 0),
        (3, 0),
        (0, 3),
    ]
    with RunStore.open(root / ".simulatte") as store:
        report = ExperimentReport(store, summary["run_id"])
        assert report.failures() == {"battery_depleted": 3}
        assert [item.stopped_at for item in report.missing()] == [pytest.approx(1036.5, abs=0.05)] * 3
        document = report.to_dict(0.95)
    assert document["configurations"][2]["label"] == "0.02 kWh/base"
    assert json.dumps(document)  # plain data


@pytest.mark.timeout(240)  # measured: 0.3 s with its run, which is bounded by 60 s
def test_without_include_an_untracked_model_is_not_captured(tmp_path: Path) -> None:
    """The guide's warning: in a Git project a model that is untracked and not in ``include`` is not part of the
    snapshot."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.experiments import run

    root = tmp_path / "plantstudy"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "model.py").write_text(block("python", "# model.py"), encoding="utf-8")
    pyproject = block("toml", "# pyproject.toml")
    (root / "pyproject.toml").write_text(pyproject[: pyproject.index("[tool.simulatte.bundle]")], encoding="utf-8")
    (root / "plant.experiment.json").write_text(block("json", '"model": "model.py:build"'), encoding="utf-8")
    with pytest.raises(ValueError, match="missing from source membership"):
        run(root / "plant.experiment.json", project=root, slots=SlotConfig(local=1), timeout=60)
