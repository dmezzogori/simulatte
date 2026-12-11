"""The registry of the plant's reference policies, ``policy(...)`` and ``plant_controller(...)`` (companion §15, F-20,
F-24; design W7; plan 4's P4-D13, P4-D14; Task 56), and an experiment that chooses a policy by name.

The experiment's project is made as plan 3's ``plant_project`` makes its own (``test_failures.py``):
``plant_named_model.py`` and ``named.py`` copied side by side, a ``pyproject.toml`` whose bundle includes both, and
``plant.json``, a declared input of the model.
"""

from __future__ import annotations

import json
import random
import shutil
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from simulatte.intralogistics.plant import (
    REFERENCE_POLICIES,
    AssignAtRelease,
    AssignAtRetrievalStart,
    ByAssignmentNearestVehicle,
    FarthestPallet,
    FifoPallet,
    NearestPallet,
    OldestRequestNearestVehicle,
    PlantController,
    PreflightError,
    RandomFreeSlot,
    RandomNearestSlot,
    RandomPallet,
    TRACE_FILE,
    DemandTrace,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    policy,
)
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.plant.config import Dist
from simulatte.intralogistics.policies import EnergyAware, NearestParking, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.routing import CongestionAwareRouter, FastestRouter, ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from tests.intralogistics.plant.support import (
    SR01_POLICIES,
    FixedComposer,
    checked_run,
    named_controller,
    sr01_config,
    sr02_config,
)

REGISTRY = {
    "area_assignment": {"AssignAtRelease": AssignAtRelease, "AssignAtRetrievalStart": AssignAtRetrievalStart},
    "storage": {"RandomFreeSlot": RandomFreeSlot, "RandomNearestSlot": RandomNearestSlot},
    "retrieval": {
        "RandomPallet": RandomPallet,
        "FifoPallet": FifoPallet,
        "NearestPallet": NearestPallet,
        "FarthestPallet": FarthestPallet,
    },
    "missions_ab": {"OldestRequestNearestVehicle": OldestRequestNearestVehicle},
    "missions_c": {"ByAssignmentNearestVehicle": ByAssignmentNearestVehicle},
    "rest": {"NearestParking": NearestParking},
    "charging": {"ThresholdThenFull": ThresholdThenFull, "EnergyAware": EnergyAware},
    "traffic": {"WaitOnly": WaitOnly, "StandardTrafficPolicy": StandardTrafficPolicy},
    "routing": {
        "ShortestDistanceRouter": ShortestDistanceRouter,
        "FastestRouter": FastestRouter,
        "CongestionAwareRouter": CongestionAwareRouter,
    },
}
"""The registry of Task 56, by slot (P4-D13: names are class names; W75: no ``StayInPlace``)."""


def test_every_name_of_the_registry_resolves_to_its_class() -> None:
    """P4-D13: the registry holds, by slot in ``SLOT_NAMES`` order, each policy's class under its class name, one name
    per class; ``policy(slot, name)`` builds an instance of it with no parameters, ``EnergyAware`` an instance of a
    subclass whose reserve ``build_plant`` sets (W97). The registry is read-only, and ``StayInPlace`` is not in it
    (W75)."""
    assert {slot: dict(names) for slot, names in REFERENCE_POLICIES.items()} == REGISTRY
    assert list(REFERENCE_POLICIES) == list(REGISTRY)
    for slot, names in REGISTRY.items():
        for name, cls in names.items():
            assert cls.__name__ == name
            built = policy(slot, name)
            assert type(built) is cls if cls is not EnergyAware else isinstance(built, cls) and type(built) is not cls
    assert isinstance(REFERENCE_POLICIES, MappingProxyType)
    assert all(isinstance(names, MappingProxyType) for names in REFERENCE_POLICIES.values())
    with pytest.raises(TypeError):
        REFERENCE_POLICIES["rest"] = {}  # type: ignore[index]
    assert all(StayInPlace not in names.values() for names in REFERENCE_POLICIES.values())


def test_policy_takes_parameters() -> None:
    """``policy(slot, name, **params)`` passes the parameters to the class."""
    charging = policy("charging", "ThresholdThenFull", threshold=0.3)
    assert isinstance(charging, ThresholdThenFull) and charging.threshold == 0.3
    assert policy("routing", "ShortestDistanceRouter", algorithm="astar").algorithm == "astar"


def test_w97_energy_aware_by_name_takes_the_plants_reserve() -> None:
    """W97: ``EnergyAware`` by its name takes the reserve ``build_plant`` derives from the plant, the energy of
    ``4 * (D + 2 * W) + truck_bed_length`` metres over ``E_max``. In SR-02 D, the longest shortest route outside the
    rows, is 30.5 m (station A to station B; the C side is joined to them only through the rows), W 15.3 m (2.5 m from a
    row's junction to its access node and 12.8 m from there to the farthest position), and E_max 1 kWh at 0.0001 kWh a
    metre: 0.0001 * (4 * (30.5 + 30.6) + 13.6) = 0.0258. Asked before, or given to a second plant, it raises; with a
    reserve given, ``policy`` builds the class itself, which keeps it; with an inactive battery the reserve is 0."""
    named = policy("charging", "EnergyAware", until=0.9)
    assert isinstance(named, EnergyAware) and named.until == 0.9
    with pytest.raises(RuntimeError, match="asked before build_plant set its reserve"):
        named.decide(None)  # type: ignore[arg-type]
    config = sr02_config()
    controller = named_controller(config, charging=named)
    build_plant(
        plant_environment(config), config, controller=controller, demand=builtin_demand(composer=FixedComposer())
    )
    assert named.reserve == pytest.approx(0.0258, abs=1e-12)
    with pytest.raises(RuntimeError, match="one instance serves one plant"):
        build_plant(
            plant_environment(config), config, controller=controller, demand=builtin_demand(composer=FixedComposer())
        )
    given = policy("charging", "EnergyAware", reserve=0.1)
    assert type(given) is EnergyAware and given.reserve == 0.1
    build_plant(
        plant_environment(config),
        config,
        controller=named_controller(config, charging=given),
        demand=builtin_demand(composer=FixedComposer()),
    )
    assert given.reserve == 0.1
    inactive = named_controller(sr01_config(), charging="EnergyAware")
    build_plant(
        plant_environment(sr01_config()),
        sr01_config(),
        controller=inactive,
        demand=builtin_demand(composer=FixedComposer()),
    )
    assert inactive.charging.reserve == 0.0  # type: ignore[union-attr]


def test_w97_a_battery_too_small_for_the_reserve_is_refused() -> None:
    """W97: a reserve not below ``until`` cannot keep its bound (a vehicle charged to ``until`` would need another
    charge), so ``build_plant`` refuses EnergyAware by its name, before it builds anything: SR-02 with 0.025 kWh needs
    0.0258 / 0.025 = 1.032 of the capacity."""
    config = sr02_config().with_overrides({"energy.E_max": Decimal("0.025")})
    env = plant_environment(config)
    with pytest.raises(ValueError, match=r"needs a reserve of 1\.032 of E_max .* not below its until=1\.0"):
        build_plant(
            env,
            config,
            controller=named_controller(config, charging="EnergyAware"),
            demand=builtin_demand(composer=FixedComposer()),
        )
    assert Coordinator.of(env) is None and not env.entities.is_named("fleet-A")


def test_an_unknown_name_lists_the_slots_names() -> None:
    """A name the slot does not have raises ``KeyError`` listing the slot's names; a name of another slot is named
    with its slot; an unknown slot lists the slots."""
    with pytest.raises(KeyError, match="RandomFreeSlot, RandomNearestSlot"):
        policy("storage", "Nearest")
    with pytest.raises(KeyError, match="'FifoPallet' is a policy of the slot 'retrieval'"):
        policy("storage", "FifoPallet")
    with pytest.raises(KeyError, match="StayInPlace"):
        policy("rest", "StayInPlace")
    with pytest.raises(KeyError, match="area_assignment, storage, retrieval"):
        policy("dispatch", "FifoPallet")


def test_plant_controller_fills_nothing_it_is_not_given() -> None:
    """W7: ``plant_controller()`` fills no slot, and ``build_plant`` refuses it listing every required slot of SR-01
    (charging is required only with an active battery, which SR-02 has)."""
    controller = plant_controller()
    assert isinstance(controller, PlantController) and controller.uses_helpers
    names = ("area_assignment", "storage", "retrieval", "missions_ab", "missions_c", "rest", "charging", "traffic")
    assert all(getattr(controller, name) is None for name in (*names, "routing"))
    required = ("area_assignment", "storage", "retrieval", "missions_ab", "missions_c", "rest", "traffic", "routing")
    for config, expected in ((sr01_config(), required), (sr02_config(), (*required[:6], "charging", *required[6:]))):
        with pytest.raises(PreflightError) as refused:
            build_plant(plant_environment(config), config, controller=plant_controller(), demand=builtin_demand())
        assert refused.value.preflight.missing == expected


def test_sr01_by_name() -> None:
    """``plant_controller(**SR01_POLICIES)`` builds SR-01 (§16.1) with the named policies, each slot an instance of its
    registry class, the charging slot empty; ``build_plant`` attaches the streams ``policy.storage`` and
    ``policy.retrieval`` to the drawing policies (R-02), and the run completes the first order."""
    assert dict(SR01_POLICIES) == {
        "area_assignment": "AssignAtRelease",
        "storage": "RandomNearestSlot",
        "retrieval": "FifoPallet",
        "missions_ab": "OldestRequestNearestVehicle",
        "missions_c": "ByAssignmentNearestVehicle",
        "rest": "NearestParking",
        "traffic": "WaitOnly",
        "routing": "ShortestDistanceRouter",
    }
    controller = plant_controller(**SR01_POLICIES)
    for slot, name in SR01_POLICIES.items():
        assert type(getattr(controller, slot)) is REGISTRY[slot][name]
    assert controller.charging is None
    config = sr01_config()
    env = plant_environment(config)
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    checked_run(plant, steps=200_000, until=2100.0)()
    assert env.failure is None and plant.orders()[0].completed


class Counting(random.Random):
    """A stream that counts its draws."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self.draws = 0

    def random(self) -> float:
        self.draws += 1
        return super().random()


def test_build_plant_attaches_the_policy_streams() -> None:
    """R-02: ``build_plant`` gives ``policy.storage`` to ``RandomNearestSlot`` and ``policy.retrieval`` to
    ``RandomPallet``, each the environment's stream of that name, once (a second ``attach`` raises, P4-D14)."""
    config = sr01_config()
    controller = plant_controller(**(SR01_POLICIES | {"retrieval": "RandomPallet"}))
    env = plant_environment(config)
    build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    assert controller.storage._stream() is env.rng("policy.storage")  # type: ignore[union-attr]
    assert controller.retrieval._stream() is env.rng("policy.retrieval")  # type: ignore[union-attr]
    with pytest.raises(RuntimeError, match="one instance serves one plant"):
        controller.storage.attach(Counting(1))  # type: ignore[union-attr]


def test_named_controller() -> None:
    """``named_controller(config, **slots)``: the reference set's names (SR-01's with ``AssignAtRetrievalStart``, W96),
    ``ThresholdThenFull`` as charging when the battery is active, and a slot given replacing the reference set's."""
    sr01 = named_controller(sr01_config())
    assert sr01.charging is None and isinstance(sr01.missions_ab, OldestRequestNearestVehicle)
    assert isinstance(sr01.area_assignment, AssignAtRetrievalStart)
    sr02 = named_controller(sr02_config())
    assert isinstance(sr02.charging, ThresholdThenFull)
    replaced = named_controller(sr02_config(), charging="EnergyAware", retrieval=NearestPallet())
    assert isinstance(replaced.charging, EnergyAware) and isinstance(replaced.retrieval, NearestPallet)


class MyRetrieval:
    """A user's retrieval helper."""

    def choose(self, view: Any, order: Any, sku: Any) -> tuple[Any, ...]:
        return view.stock(sku)


def test_a_user_object_replaces_one_slot() -> None:
    """An object is used as given (a user policy, or a reference policy built with ``policy(...)`` and parameters)."""
    mine = MyRetrieval()
    charging = policy("charging", "ThresholdThenFull", threshold=0.4)
    controller = plant_controller(**(SR01_POLICIES | {"retrieval": mine, "charging": charging}))
    assert controller.retrieval is mine and controller.charging is charging
    assert isinstance(controller.storage, RandomNearestSlot)


def test_a_reference_class_given_for_another_slot_raises() -> None:
    """A reference policy given for another slot raises ``TypeError`` naming its slot, whether given as an instance
    or as its class; a reference class given for its own slot asks for an instance or the name."""
    with pytest.raises(TypeError, match="FifoPallet is a reference policy of the slot 'retrieval'"):
        plant_controller(storage=FifoPallet())
    with pytest.raises(TypeError, match="WaitOnly is a reference policy of the slot 'traffic'"):
        plant_controller(routing=WaitOnly)
    with pytest.raises(TypeError, match="an instance or the name"):
        plant_controller(retrieval=FifoPallet)
    with pytest.raises(KeyError, match="'FifoPallet' is a policy of the slot 'retrieval'"):
        plant_controller(storage="FifoPallet")


def test_uses_helpers_false_with_the_reference_missions_slot_raises() -> None:
    """``OldestRequestNearestVehicle`` asks the storage and retrieval helpers, so ``uses_helpers=False`` with it raises
    ``ValueError``; with a missions slot of the user's it is accepted."""
    with pytest.raises(ValueError, match="uses_helpers=False"):
        plant_controller(missions_ab="OldestRequestNearestVehicle", uses_helpers=False)
    with pytest.raises(ValueError, match="uses_helpers=False"):
        plant_controller(missions_ab=OldestRequestNearestVehicle(), uses_helpers=False)
    controller = plant_controller(missions_c="ByAssignmentNearestVehicle", uses_helpers=False)
    assert controller.uses_helpers is False


# --- An experiment by policy name ------------------------------------------------------------------------------------

WARM_UP = 300.0
"""The warm-up of ``plant_named_model.py`` (its ``WARM_UP``); ``plant.json`` holds the same value."""
HORIZON = 3600.0


def named_project(root: Path) -> Path:
    """A project at `root` for the model of ``plant_named_model.py``: the model and ``named.py`` copied beside each
    other, a ``pyproject.toml`` whose bundle includes both, and ``plant.json``, SR-01 with interarrival
    exponential(600), a warm-up of :data:`WARM_UP` and an observation to :data:`HORIZON`."""
    root.mkdir()
    here = Path(__file__).parent
    for name in ("plant_named_model.py", "named.py"):
        shutil.copyfile(here / name, root / name)
    (root / "pyproject.toml").write_text(
        '[tool.simulatte.bundle]\ninclude = ["plant_named_model.py", "named.py"]\n', encoding="utf-8"
    )
    values = {
        "demand.order_interarrival_time": Dist.exponential(600),
        "run.warm_up": WARM_UP,
        "run.observation_duration": HORIZON - WARM_UP,
    }
    sr01_config().with_overrides(values).write(root / "plant.json")
    return root


@pytest.mark.timeout(240)
def test_an_experiment_by_policy_name(tmp_path: Path) -> None:
    """Two configurations of the retrieval policy by name, ``FifoPallet`` and ``NearestPallet``, two replications each,
    run locally: equal replication indices draw the same demand in both (AC-14's outcome: the demand streams are the
    environment's, whatever the policies), read from each replication's ``demand-trace.jsonl``; and a paired
    comparison against ``FifoPallet`` is reported."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.execution.store import RunStore
    from simulatte.experiments import run
    from simulatte.experiments.results import ExperimentReport

    root = named_project(tmp_path / "project")
    experiment = {
        "schema": 1,
        "name": "plant-retrieval",
        "model": "plant_named_model.py:build",
        "replications": {"count": 2},
        "configurations": {
            "explicit": [
                {"label": "FifoPallet", "parameters": {"retrieval": "FifoPallet"}},
                {"label": "NearestPallet", "parameters": {"retrieval": "NearestPallet"}},
            ]
        },
    }
    path = root / "plant-retrieval.experiment.json"
    path.write_text(json.dumps(experiment), encoding="utf-8")
    summary = run(path, project=root, slots=SlotConfig(local=1), timeout=240)
    with RunStore.open(root / ".simulatte") as store:
        report = ExperimentReport(store, summary["run_id"])
        missing = report.missing()
        assert missing == [], [(item.error, item.failure_kind, item.diagnosis) for item in missing]
        assert summary["status"] == "completed"
        traces: dict[tuple[int, int], str] = {}
        for item in store.replications(summary["run_id"], status="succeeded"):
            result = store.result(item["attempt"])
            trace = DemandTrace.read(result.path / "artifacts" / TRACE_FILE)
            traces[(item["configuration"], item["index"])] = trace.sha256
        assert sorted(traces) == [(0, 0), (0, 1), (1, 0), (1, 1)]
        assert traces[(0, 0)] == traces[(1, 0)] and traces[(0, 1)] == traces[(1, 1)]
        assert traces[(0, 0)] != traces[(0, 1)]
        # W91: the results name each replication's demand trace by the trace's own hash.
        listed = report.to_dict()["replications"]
        assert {(item["configuration"], item["index"]): item["artifacts"][TRACE_FILE] for item in listed} == traces
        paired = report.paired("FifoPallet/base", 0.95)
        rows = {(row.label, row.kpi): row for row in paired}
        completed = rows["NearestPallet/base", "coordinator/orders_due_completed"]
        assert completed.paired.n == 2 and completed.removed_by_failure == 0
