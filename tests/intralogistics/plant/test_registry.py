"""The registry of the plant's reference policies, ``policy(...)`` and ``plant_controller(...)``, and an experiment
that chooses a policy by name.

The experiment's project is made as ``plant_project`` makes its own (``test_failures.py``):
``plant_named_model.py`` and ``named.py`` copied side by side, a ``pyproject.toml`` whose bundle includes both, and
``plant.json``, a declared input of the model.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import warnings
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from simulatte.intralogistics.plant import (
    REFERENCE_POLICIES,
    AssignAtRelease,
    AssignAtRetrievalStart,
    BatteryWarning,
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
"""The registry, by slot: names are class names, and ``StayInPlace`` is not among the rest policies (a ``Stay`` on a
service node is invalid under congestion, and every plant mission ends on one)."""


def test_every_name_of_the_registry_resolves_to_its_class() -> None:
    """The registry holds, by slot in ``SLOT_NAMES`` order, each policy's class under its class name, one name
    per class; ``policy(slot, name)`` builds an instance of it with no parameters, ``EnergyAware`` an instance of a
    subclass whose reserve ``build_plant`` sets. The registry is read-only, and ``StayInPlace`` is not in it."""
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


def test_energy_aware_by_name_takes_the_plants_reserve() -> None:
    """``EnergyAware`` by its name takes the reserve ``build_plant`` derives from the plant, the energy of ``4 * (D + 2
    * W) + truck_bed_length`` metres over ``E_max``. In the small plant with batteries (``sr02_config()``) D, the
    longest shortest route outside the rows, is 30.5 m (station A to station B; the C side is joined to them only
    through the rows), W 15.3 m (2.5 m from a row's junction to its access node and 12.8 m from there to the farthest
    position), and E_max 1 kWh at 0.0001 kWh a metre: 0.0001 * (4 * (30.5 + 30.6) + 13.6) = 0.0258. Asked before, or
    given to a second plant, it raises; with a reserve given, ``policy`` builds the class itself, which keeps it; with
    an inactive battery the reserve is 0."""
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


def test_a_battery_too_small_for_the_reserve_is_refused() -> None:
    """A reserve not below ``until`` cannot keep its bound (a vehicle charged to ``until`` would need another charge),
    so ``build_plant`` refuses EnergyAware by its name, before it builds anything: the small plant with batteries with
    0.025 kWh needs 0.0258 / 0.025 = 1.032 of the capacity."""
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


def _build(e_max: str, charging: Any = "EnergyAware", *, error: bool = False) -> Any:
    """The small plant with batteries with ``E_max`` `e_max` built with `charging`; with `error`, a ``BatteryWarning``
    raises."""
    config = sr02_config().with_overrides({"energy.E_max": Decimal(e_max)})
    env = plant_environment(config)
    with warnings.catch_warnings():
        warnings.simplefilter("error" if error else "ignore", BatteryWarning)
        build_plant(
            env,
            config,
            controller=named_controller(config, charging=charging),
            demand=builtin_demand(composer=FixedComposer()),
        )
    return env


def _refusal(e_max: str, charging: Any = "EnergyAware") -> str:
    with pytest.raises(ValueError) as refused:
        _build(e_max, charging)
    return str(refused.value)


def test_the_refusal_gives_the_bound_and_the_least_battery_that_passes() -> None:
    """The refusal gives ``E_max``, the metres of the bound, ``4 x (D + 2 x W) + bed`` with its terms (here D
    30.5 m, W 15.3 m, the bed 13.6 m, 258 m in all, 0.0258 kWh at 0.0001 kWh a metre) and the least ``E_max`` with four
    significant digits that passes; with ``until`` 1 the battery is what to change. It adds that a battery that only
    passes is not a size to run at, with the size below which the build warns."""
    message = _refusal("0.025")
    assert "the energy of 258.0 m, 4 x (D + 2 x W) + bed with D 30.5 m, W 15.3 m and the bed 13.6 m" in message
    assert "0.0258 kWh at 0.0001 kWh a metre, against E_max 0.025 kWh" in message
    assert "the battery is too small for this plant: the least E_max that passes with until=1.0 is 0.02581 kWh" in (
        message
    )
    assert "not a size to run at: with until=1.0, below 0.0516 kWh build_plant warns" in message
    assert "raise until" not in message


@pytest.mark.parametrize(("e_max", "until"), [("0.0127", None), ("0.0007", None), ("0.03", 0.05), ("1", 0.02)])
def test_every_size_the_refusal_suggests_builds_as_it_says(e_max: str, until: float | None) -> None:
    """Each suggested value is the least of four significant digits that the build's own test accepts, tested
    as the decimal a user writes: the ``E_max`` that passes builds and the one below it on that grid is refused; the
    ``until`` that passes builds; the ``E_max`` and ``until`` named as sizes to run at build without a warning. The
    suggestions are computed in decimals: rounded through floats, a suggested value can fall just below the bound and
    be refused (0.0258 kWh suggested from 0.0127, ``until`` 0.86 at 0.03 kWh with ``until`` 0.05)."""
    charging = "EnergyAware" if until is None else policy("charging", "EnergyAware", until=until)
    message = _refusal(e_max, charging)
    current = until if until is not None else 1.0

    def named(value: float) -> Any:
        return policy("charging", "EnergyAware", until=value)

    passing = re.search(r"the least E_max that passes (?:with until=\S+ )?is (\S+) kWh", message)
    running = re.search(r"below (\S+) kWh build_plant warns", message)
    assert passing is not None and running is not None
    _build(passing.group(1), named(current))
    grid = Decimal(passing.group(1))
    below = grid - Decimal(1).scaleb(grid.adjusted() - 3)
    with pytest.raises(ValueError):
        _build(str(below), named(current))
    _build(running.group(1), named(current), error=True)
    raised = re.search(r"raise until to (\S+) or more", message)
    if raised is not None:
        _build(e_max, named(float(raised.group(1))))
        quiet = re.search(r"to (\S+) or more to build without a BatteryWarning", message)
        if quiet is not None:
            _build(e_max, named(float(quiet.group(1))), error=True)


def test_the_refusal_names_until_when_it_is_the_small_term() -> None:
    """The small plant with batteries with its 1 kWh needs a reserve of 0.0258, which ``until`` 0.02 does not exceed:
    the refusal says to raise ``until`` above the reserve, and to 0.0516 to build without a warning, does not blame the
    battery, and gives the ``E_max`` that this ``until`` would need."""
    message = _refusal("1", policy("charging", "EnergyAware", until=0.02))
    assert "needs a reserve of 0.0258 of E_max" in message and "not below its until=0.02" in message
    assert "until=0.02 is the small term: raise until to 0.02581 or more (at most 1)" in message
    assert "and to 0.0516 or more to build without a BatteryWarning" in message
    assert "with until=0.02 the least E_max that passes is 1.291 kWh" in message
    assert "the battery is too small for this plant" not in message
    assert "build_plant warns (BatteryWarning)" in message and "too small to run at" not in message


def test_a_derived_reserve_above_half_of_until_warns_that_the_battery_is_too_small() -> None:
    """A derived reserve above half of ``until`` warns (``BatteryWarning``) that the battery is too small to run at,
    before the build: the small plant with batteries with 0.05 kWh needs 0.516 of it, and 0.0516 kWh, the least
    ``E_max`` that the warning names, keeps the reserve at exactly half of ``until`` and builds without it. 0.06 kWh
    (0.43) does not warn, nor does a reserve of your own. With the warning made an error, nothing is built."""
    config = sr02_config().with_overrides({"energy.E_max": Decimal("0.05")})
    named = named_controller(config, charging="EnergyAware")
    with pytest.warns(BatteryWarning) as caught:
        build_plant(
            plant_environment(config), config, controller=named, demand=builtin_demand(composer=FixedComposer())
        )
    assert named.charging.reserve == pytest.approx(0.516)  # type: ignore[union-attr]
    assert len(caught) == 1 and caught[0].filename == __file__
    message = str(caught[0].message)
    assert "derived a reserve of 0.516 of E_max, more than half of its until=1.0" in message
    assert "the battery of 0.05 kWh is too small to run at" in message
    assert "the least E_max that keeps the reserve at half of until or below is 0.0516 kWh" in message
    for e_max, charging in (
        ("0.0516", "EnergyAware"),
        ("0.06", "EnergyAware"),
        ("0.05", policy("charging", "EnergyAware", reserve=0.9)),
    ):
        _build(e_max, charging, error=True)
    env = plant_environment(config)
    with warnings.catch_warnings():
        warnings.simplefilter("error", BatteryWarning)
        with pytest.raises(BatteryWarning):
            build_plant(
                env,
                config,
                controller=named_controller(config, charging="EnergyAware"),
                demand=builtin_demand(composer=FixedComposer()),
            )
    assert Coordinator.of(env) is None and not env.entities.is_named("fleet-A")


def test_a_small_until_is_named_in_the_warning() -> None:
    """With the 1 kWh of the small plant with batteries (reserve 0.0258) and ``until`` 0.05 the warning says to raise
    ``until`` to 0.0516, which builds without it, not that the battery is too small."""
    with pytest.warns(BatteryWarning, match=r"until=0\.05 is the small term: raise until to 0\.0516 or more") as caught:
        build_plant(
            plant_environment(sr02_config()),
            sr02_config(),
            controller=named_controller(sr02_config(), charging=policy("charging", "EnergyAware", until=0.05)),
            demand=builtin_demand(composer=FixedComposer()),
        )
    assert "too small to run at" not in str(caught[0].message)
    _build("1", policy("charging", "EnergyAware", until=0.0516), error=True)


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
    """No slot has a default: ``plant_controller()`` fills no slot, and ``build_plant`` refuses it listing every
    required slot of the small reference plant (charging is required only with an active battery)."""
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
    """``plant_controller(**SR01_POLICIES)`` builds the small reference plant with the named policies, each slot an
    instance of its registry class, the charging slot empty; ``build_plant`` attaches the streams ``policy.storage`` and
    ``policy.retrieval`` to the drawing policies, and the run completes the first order."""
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
    """``build_plant`` gives ``policy.storage`` to ``RandomNearestSlot`` and ``policy.retrieval`` to
    ``RandomPallet``, each the environment's stream of that name, once (a second ``attach`` raises)."""
    config = sr01_config()
    controller = plant_controller(**(SR01_POLICIES | {"retrieval": "RandomPallet"}))
    env = plant_environment(config)
    build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    assert controller.storage._stream() is env.rng("policy.storage")  # type: ignore[union-attr]
    assert controller.retrieval._stream() is env.rng("policy.retrieval")  # type: ignore[union-attr]
    with pytest.raises(RuntimeError, match="one instance serves one plant"):
        controller.storage.attach(Counting(1))  # type: ignore[union-attr]


def test_named_controller() -> None:
    """``named_controller(config, **slots)``: the reference set's names (``SR01_POLICIES`` with
    ``AssignAtRetrievalStart``), ``ThresholdThenFull`` as charging when the battery is active, and a slot given
    replacing the reference set's."""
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
    other, a ``pyproject.toml`` whose bundle includes both, and ``plant.json``, the small reference plant with
    interarrival exponential(600), a warm-up of :data:`WARM_UP` and an observation to :data:`HORIZON`."""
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
    run locally: equal replication indices draw the same demand in both (the demand streams are the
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
        # the results name each replication's demand trace by the trace's own hash.
        listed = report.to_dict()["replications"]
        assert {(item["configuration"], item["index"]): item["artifacts"][TRACE_FILE] for item in listed} == traces
        paired = report.paired("FifoPallet/base", 0.95)
        rows = {(row.label, row.kpi): row for row in paired}
        completed = rows["NearestPallet/base", "coordinator/orders_due_completed"]
        assert completed.paired.n == 2 and completed.removed_by_failure == 0
