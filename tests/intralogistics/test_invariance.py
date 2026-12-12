"""Observer invariance and determinism of the advanced intralogistics example (spec §13, §17).

The real ``examples/intralogistics_advanced.py`` (16 nodes, four buffers, 5 AGVs, its own replenishment process, an
8-hour shift) runs through ``runpy`` under five observer configurations. The example attaches a ``FleetKPIs`` and a
``FleetTimeSeries`` to its fleet itself; the test swaps the environment and those two classes for configured versions:

- ``none``: no subscriber of domain events (the two collectors become inert stand-ins), default logging;
- ``default``: the example's collectors, default logging and the semantic digest;
- ``kpi``: a ``level="kpi"`` trace recorder plus ``TrafficKPIs``;
- ``full``: a ``level="full"`` trace recorder plus ``TrafficKPIs``;
- ``everything``: a full trace in small chunks, ``TrafficKPIs``, ``DEBUG`` logging to a file and ``debug=True``.

The canonical final state compared across all five is :func:`final_state`: ``env.now``, the snapshot of every live
entity (vehicles, buffers and their pallets, the coordinator's open requests, the fleet), every vehicle's time
allocation and utilization, the state of every RNG stream and every transport request opened, with its mission (state
and times). Missions are not entities, so the test collects the requests as they are opened. It reads only the model.
Among the four instrumented configurations the digests, the printed report and every KPI scalar present in more than
one of them are identical (exact equality), full traces verify, and fresh processes with different ``PYTHONHASHSEED``
values reproduce the digest.

Everything above runs twice: with the example's own free-flow fleet and with every fleet on a ``ReservationController``
(vehicle length 0, see :func:`reserve_every_fleet`), so that the traffic entities, the claims, the waits and the
deadlock resolution are held to the same invariance: a run with no subscriber at all ends in the same state as the
observed runs, with the same digest and the same trace.
"""

from __future__ import annotations

import contextlib
import io
import os
import runpy
import subprocess
import sys
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pytest

import simulatte.environment
import simulatte.intralogistics as intralogistics
from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics import AGV, AGVState, Coordinator, Fleet, FleetKPIs, TrafficKPIs, TransportRequest
from simulatte.trace import ChunkLimits, Trace, TraceRecorder

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "intralogistics_advanced.py"
CONFIGURATIONS = ("none", "default", "kpi", "full", "everything")
INSTRUMENTED = ("default", "kpi", "full", "everything")


class Inert:
    """Stand-in for a collector of the example when nothing may subscribe: attaches nothing, plots nothing, has no
    scalar."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    def attach(self, env: Environment) -> Inert:
        return self

    def scalars(self) -> dict[str, float]:
        return {}

    def __getattr__(self, name: str) -> Any:
        if name.startswith("plot_"):
            return lambda *args, **kwargs: None
        raise AttributeError(name)


def reserve_every_fleet(patch: Any) -> None:
    """Replace, through `patch.setattr`, the fleet and the vehicle type that the examples build with versions that put
    every fleet on its own ``ReservationController`` and give every vehicle type a length of 0. Nothing is attached to
    the environment: the controller subscribes to no event."""
    from simulatte.intralogistics import AGVType, ReservationController
    from simulatte.intralogistics import builders as intralogistics_builders

    class Reserved(Fleet):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            controller = ReservationController(env=kwargs["env"], graph=kwargs["graph"])
            super().__init__(*args, **{**kwargs, "traffic_controller": controller})

    def with_length(*args: Any, **kwargs: Any) -> AGVType:
        if kwargs.get("length") is None:
            kwargs["length"] = 0.0
        return AGVType(*args, **kwargs)

    for module in (intralogistics, intralogistics_builders):
        patch.setattr(module, "Fleet", Reserved)
        patch.setattr(module, "AGVType", with_length)


class FleetKPIsWithTraffic(FleetKPIs):
    """The example's KPI collector, which also attaches ``TrafficKPIs`` to the same fleet."""

    def attach(self, env: Environment) -> FleetKPIsWithTraffic:
        TrafficKPIs(self.scope).attach(env)  # ty: ignore[invalid-argument-type]  # the scope of a fleet collector
        return super().attach(env)


class CountingEnvironment(Environment):
    processed_steps = 0

    def step(self) -> None:
        self.processed_steps += 1
        super().step()


@dataclass
class Outcome:
    state: dict[str, Any]
    digest: str | None
    kpis: dict[str, float]
    report: str
    trace_path: Path | None


def final_state(env: CountingEnvironment, requests: list[TransportRequest]) -> dict[str, Any]:
    """The model's final state, read without any observer (see the module docstring); `requests` were opened."""
    agvs = [entity for entity in env.entities.live() if isinstance(entity, AGV)]
    (coordinator,) = (entity for entity in env.entities.live() if isinstance(entity, Coordinator))

    def mission(request: TransportRequest) -> dict[str, Any] | None:
        found = request.mission
        if found is None:
            return None
        return {
            "id": found.id,
            "agv": found.agv.id,
            "state": found.state.value,
            "times": (
                found.confirmed_at,
                found.started_at,
                found.picked_up_at,
                found.dropped_off_at,
                found.concluded_at,
            ),
        }

    return {
        "now": env.now,
        "steps": env.processed_steps,
        "entities": env.entities.snapshot(),
        "agvs": {
            agv.id: {
                "allocation": {state.name: agv.time_allocation()[state] for state in AGVState},
                "utilization": agv.utilization(),
                "durations": {state.name: agv.state_durations[state] for state in AGVState},
            }
            for agv in agvs
        },
        "open": [request.id for request in coordinator.requests],
        "rng": {name: stream.getstate() for name, stream in sorted(env._streams.items())},
        "requests": {
            request.id: (request.pallet.id, request.destination.id, request.opened_at, mission(request))
            for request in requests
        },
    }


def run_example(configuration: str, tmp_path: Path, *, reserved: bool = False) -> Outcome:
    """Run the advanced example under `configuration` and return what the comparisons need; `reserved` puts its fleet on
    a ``ReservationController``."""
    trace_path = tmp_path / f"fleet-{configuration}.simtrace"
    created: list[CountingEnvironment] = []
    opened: list[TransportRequest] = []
    real_request = Coordinator.request

    def request(coordinator: Coordinator, *args: Any) -> TransportRequest:
        made = real_request(coordinator, *args)
        opened.append(made)  # missions are not entities; keep the requests for final_state
        return made

    def make_environment(**kwargs: Any) -> Environment:
        if configuration == "everything":
            env = CountingEnvironment(**kwargs, log_level="DEBUG", log_file=tmp_path / "fleet.log", debug=True)
            TraceRecorder(env, trace_path, chunk_limits=ChunkLimits(max_events=500))
        else:
            env = CountingEnvironment(**kwargs)
            if configuration == "default":
                env.enable_digest()
            elif configuration == "kpi":
                TraceRecorder(env, trace_path, level="kpi")
            elif configuration == "full":
                TraceRecorder(env, trace_path)
        created.append(env)
        return env

    printed = io.StringIO()
    with pytest.MonkeyPatch.context() as monkeypatch, contextlib.redirect_stdout(printed):
        plotting = find_spec("matplotlib") is not None
        if plotting:
            import matplotlib.pyplot

            monkeypatch.setattr(matplotlib.pyplot, "show", lambda *args, **kwargs: None)
        monkeypatch.setattr(simulatte.environment, "Environment", make_environment)
        monkeypatch.setattr(Coordinator, "request", request)
        if reserved:
            reserve_every_fleet(monkeypatch)
        if configuration == "none":
            monkeypatch.setattr(intralogistics, "FleetKPIs", Inert)
            monkeypatch.setattr(intralogistics, "FleetTimeSeries", Inert)
        elif configuration in ("kpi", "full", "everything"):
            monkeypatch.setattr(intralogistics, "FleetKPIs", FleetKPIsWithTraffic)
        example_globals = runpy.run_path(str(EXAMPLE), run_name="__main__" if plotting else "__headless__")
        if not plotting:
            example_globals["main"](plot=False)  # still executes the complete simulation and collectors
    report = printed.getvalue()

    (env,) = created
    if configuration == "none":
        assert not any(
            issubclass(cls, DomainEvent) or issubclass(DomainEvent, cls)
            for subscription in env.bus._subscriptions
            for cls in subscription._classes
        )
    fingerprint = env.fingerprint()
    assert (fingerprint.digest is not None) == (configuration != "none")
    recorded = configuration in ("kpi", "full", "everything")
    return Outcome(
        final_state(env, opened), fingerprint.digest, fingerprint.kpis, report, trace_path if recorded else None
    )


@pytest.fixture(scope="module", params=["free_flow", "reservation"])
def outcomes(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> dict[str, Outcome]:
    """Every configuration run once, under free flow and under reservation; the tests below compare them."""
    return {
        configuration: run_example(
            configuration, tmp_path_factory.mktemp(configuration), reserved=request.param == "reservation"
        )
        for configuration in CONFIGURATIONS
    }


def test_final_state_is_independent_of_observers(outcomes: dict[str, Outcome]) -> None:
    reference = outcomes["none"].state
    assert reference["now"] == 28800.0
    assert any(agv["allocation"]["CHARGING"] > 0 for agv in reference["agvs"].values())
    assert any(agv["utilization"] > 0.1 for agv in reference["agvs"].values())
    assert any(
        mission is not None and mission["state"] == "concluded" for *_, mission in reference["requests"].values()
    )
    for configuration in INSTRUMENTED:
        assert outcomes[configuration].state == reference, configuration

    # The example's report up to its KPI section (counts, fulfillment time, inventories, fleet report), which every
    # configuration prints, must match too; the KPIs of the inert stand-in are "-".
    orders = outcomes["none"].report.split("Fleet KPIs:")[0]
    assert "Completed: " in orders and "Failed: " in orders
    for configuration in INSTRUMENTED:
        assert outcomes[configuration].report.split("Fleet KPIs:")[0] == orders, configuration


def test_digest_report_and_shared_kpis_are_identical_across_instrumented_configurations(
    outcomes: dict[str, Outcome],
) -> None:
    digests = {configuration: outcomes[configuration].digest for configuration in INSTRUMENTED}
    assert len(set(digests.values())) == 1, digests
    assert next(iter(digests.values())) is not None

    everything = outcomes["everything"].kpis
    assert any(key.endswith("/throughput") for key in everything)
    assert any(key.endswith("/utilization") for key in everything)
    assert any(key.endswith("/mission_time") for key in everything)
    for configuration in ("kpi", "full"):
        assert outcomes[configuration].kpis == everything, configuration
    assert outcomes["default"].kpis.keys() <= everything.keys()
    shared = outcomes["default"].kpis.keys() & everything.keys()
    assert shared and {key: outcomes["default"].kpis[key] for key in shared} == {key: everything[key] for key in shared}

    # The example's own report (counts, inventories, KPIs, fleet utilization) does not depend on the observers.
    report = outcomes["default"].report
    assert "Fleet utilization:" in report and "Fleet KPIs:" in report
    for configuration in INSTRUMENTED:
        assert outcomes[configuration].report == report, configuration


def test_recorded_traces_verify(outcomes: dict[str, Outcome]) -> None:
    for configuration in ("full", "everything"):
        path = outcomes[configuration].trace_path
        assert path is not None
        trace = Trace.open(path)
        assert trace.outcome == "completed"
        assert trace.verify() is True, configuration
        assert trace.fingerprint is not None and trace.fingerprint.digest == outcomes[configuration].digest
    path = outcomes["kpi"].trace_path
    assert path is not None
    assert Trace.open(path).verify() == "not_verifiable"


_HASH_SEED_SCRIPT = """
import runpy
import sys
from importlib.util import find_spec

plotting = find_spec("matplotlib") is not None
if plotting:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot
    matplotlib.pyplot.show = lambda *args, **kwargs: None

import simulatte.environment

if sys.argv[2] == "reservation":
    from tests.intralogistics.test_invariance import reserve_every_fleet

    class Patch:
        setattr = staticmethod(setattr)

    reserve_every_fleet(Patch)

real_environment = simulatte.environment.Environment
created = []


def make_environment(**kwargs):
    env = real_environment(**kwargs)
    env.enable_digest()
    created.append(env)
    return env


simulatte.environment.Environment = make_environment
example_globals = runpy.run_path(sys.argv[1], run_name="__main__" if plotting else "__headless__")
if not plotting:
    example_globals["main"](plot=False)
(env,) = created
print("DIGEST", env.fingerprint().digest)
"""


def test_digest_is_stable_across_hash_seeds_in_fresh_processes(
    outcomes: dict[str, Outcome], request: pytest.FixtureRequest
) -> None:
    variant = request.node.callspec.params["outcomes"]
    for hash_seed in ("0", "1", "123"):
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                _HASH_SEED_SCRIPT,
                str(EXAMPLE),
                "reservation" if variant == "reservation" else "free_flow",
            ],
            cwd=EXAMPLE.parents[1],
            env={**os.environ, "PYTHONHASHSEED": hash_seed, "MPLBACKEND": "Agg"},
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines()[-1] == f"DIGEST {outcomes['default'].digest}", hash_seed
