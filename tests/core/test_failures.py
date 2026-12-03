"""Typed run failures: ``RunFailure``, its ``Diagnosis`` and ``fail`` (design W18, §5.7)."""

from __future__ import annotations

import json
import pickle
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
import simpy

from simulatte import RunFailure
from simulatte._wire import FrozenMap, freeze
from simulatte.environment import Environment
from simulatte.events import Event, RunFailed
from simulatte.failures import Diagnosis, fail
from simulatte.stopping import FinitePopulation, Horizon, Population, execute_until
from simulatte.trace import Trace, TraceRecorder


def full_diagnosis() -> Diagnosis:
    return Diagnosis(
        time=12.5,
        vehicles=("agv-1", "agv-2"),
        missions=("mission-3",),
        positions=("rack-1/0", "rack-1/1"),
        held=(("agv-1", ("segment-1", "segment-2")), ("agv-2", ("segment-3",))),
        requested=(("agv-1", ("segment-3",)), ("agv-2", ("segment-1",))),
        slot="dispatch",
        inputs=freeze({"pallets": ("pallet-1",), "levels": {"agv-1": 0.5}}),  # ty: ignore[invalid-argument-type]
        decision="assign pallet-1 to agv-1",
        rule="a vehicle carries one pallet",
        detail=freeze({"passes": 3, "note": "x"}),  # ty: ignore[invalid-argument-type]
    )


def failing_process(env: Environment, diagnosis: Diagnosis) -> Generator[simpy.Event, Any, None]:
    yield env.timeout(2)
    raise RunFailure("deadlock", "agv-1 and agv-2 wait for each other", diagnosis)


def test_failure_survives_simpy_reraise() -> None:
    env = Environment()
    diagnosis = Diagnosis(time=2.0, vehicles=("agv-1", "agv-2"))
    env.process(failing_process(env, diagnosis))
    with pytest.raises(RunFailure) as caught:
        env.run()
    failure = caught.value
    assert failure.kind == "deadlock"
    assert failure.message == "agv-1 and agv-2 wait for each other"
    assert failure.diagnosis == diagnosis
    assert failure.args == ("deadlock", "agv-1 and agv-2 wait for each other", diagnosis)
    original = failure.__cause__
    assert isinstance(original, RunFailure)
    assert original is not failure
    assert (original.kind, original.message, original.diagnosis) == (failure.kind, failure.message, diagnosis)
    assert str(failure) == "deadlock: agv-1 and agv-2 wait for each other"


def test_failure_survives_a_parent_process_that_waits() -> None:
    env = Environment()
    diagnosis = full_diagnosis()

    def parent() -> Generator[simpy.Event, Any, None]:
        yield env.process(failing_process(env, diagnosis))

    env.process(parent())
    with pytest.raises(RunFailure) as caught:
        env.run()
    failure = caught.value
    assert (failure.kind, failure.message, failure.diagnosis) == (
        "deadlock",
        "agv-1 and agv-2 wait for each other",
        diagnosis,
    )
    assert env.now == 2.0
    chain = []
    cause: BaseException | None = failure
    while cause is not None:
        chain.append(cause)
        cause = cause.__cause__
    assert all(isinstance(link, RunFailure) and link.diagnosis == diagnosis for link in chain)
    assert len(chain) == 3  # re-raised by the parent, then by the environment


def test_a_reported_failure_stops_the_run_where_it_is() -> None:
    """Two processes wait on one event and both fail when it is processed: the first failure is the run's, with one
    ``run.failed``; an event already scheduled at that instant is not processed, and a later run raises the same
    failure (design §5.7)."""
    env = Environment()
    seen: list[RunFailed] = []
    env.bus.subscribe(seen.append, (RunFailed,))
    gate = env.event()
    ticks: list[float] = []

    def failing(name: str) -> Generator[simpy.Event, Any, None]:
        yield gate
        fail(env, "deadlock", name, Diagnosis(time=float(env.now)))

    def ticker() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(0)  # scheduled at the gate's instant, after it
        ticks.append(float(env.now))

    def opener() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(1)
        gate.succeed()
        env.process(ticker())

    env.process(failing("first"))
    env.process(failing("second"))
    env.process(opener())
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert caught.value.message == "first" and env.failure is caught.value
    assert [event.message for event in seen] == ["first"] and ticks == []
    with pytest.raises(RunFailure) as again:
        env.run()
    assert again.value is caught.value and env.now == 1.0


def test_a_failure_in_the_step_that_processes_the_until_event_reaches_run() -> None:
    """A process waiting on the stop event of ``run(until=E)`` fails when E is processed, ahead of SimPy's stop
    callback, which then ends the run normally: run() raises the failure all the same, and so does a later
    ``run(until=E)``, for which SimPy returns at once since E is processed."""
    env = Environment()
    gate = env.event()

    def waiting() -> Generator[simpy.Event, Any, None]:
        yield gate
        fail(env, "deadlock", "at the gate", Diagnosis(time=float(env.now)))

    def opener() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(1)
        gate.succeed("opened")

    env.process(waiting())
    env.process(opener())
    env.run(until=0.5)  # the process waits on the gate before run(until=gate) adds its stop callback
    with pytest.raises(RunFailure) as caught:
        env.run(until=gate)
    assert caught.value.message == "at the gate" and env.failure is caught.value and env.now == 1.0
    with pytest.raises(RunFailure) as again:
        env.run(until=gate)
    assert again.value is caught.value


def test_a_failure_raised_directly_stops_the_run() -> None:
    """A ``RunFailure`` raised without :func:`fail` is reported as it reaches run(): one ``run.failed``, the run's
    failure set, and a later run() or step() raises it again without processing anything."""
    env = Environment()
    seen: list[RunFailed] = []
    env.bus.subscribe(seen.append, (RunFailed,))
    diagnosis = Diagnosis(time=2.0, vehicles=("agv-1", "agv-2"))
    ticks: list[float] = []

    def ticker() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(5)
        ticks.append(float(env.now))

    env.process(failing_process(env, diagnosis))
    env.process(ticker())
    with pytest.raises(RunFailure) as caught:
        env.run()
    failure = caught.value
    assert env.failure is failure and env._run_failed
    assert [(float(event.t), event.kind, event.message) for event in seen] == [
        (2.0, "deadlock", "agv-1 and agv-2 wait for each other")
    ]
    assert seen[0].diagnosis == freeze(diagnosis.to_dict())
    for advance in (env.run, env.step):
        with pytest.raises(RunFailure) as again:
            advance()
        assert again.value is failure
    assert ticks == [] and env.now == 2.0 and len(seen) == 1


def test_a_failure_raised_directly_is_reported_by_a_manual_step() -> None:
    """Review I2: under manual stepping, the step that a ``RunFailure`` raised without :func:`fail` reaches reports it:
    the run's failure is that failure, ``run.failed`` is emitted once, a process due at 3 never runs, and every later
    step raises the same failure."""
    env = Environment()
    seen: list[RunFailed] = []
    env.bus.subscribe(seen.append, (RunFailed,))
    ticks: list[float] = []

    def ticker() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(3)
        ticks.append(float(env.now))

    env.process(failing_process(env, Diagnosis(time=2.0)))
    env.process(ticker())
    env.activate()
    with pytest.raises(RunFailure) as caught:
        for _ in range(10):
            env.step()
    failure = caught.value
    assert env.failure is failure and env._run_failed and env.now == 2.0
    assert [(float(event.t), event.kind) for event in seen] == [(2.0, "deadlock")]
    for _ in range(2):
        with pytest.raises(RunFailure) as again:
            env.step()
        assert again.value is failure
    assert ticks == [] and env.now == 2.0 and len(seen) == 1


def test_a_failure_raised_directly_is_reported_under_execute_until(tmp_path: Path) -> None:
    """Review I2: a managed run (``execute_until``) reports a ``RunFailure`` raised without :func:`fail`: the run's
    failure is set and the trace records ``run.failed`` and the outcome ``failed``."""
    path = tmp_path / "run.simtrace"
    env = Environment(seed=1)
    recorder = TraceRecorder(env, path)
    env.process(failing_process(env, Diagnosis(time=2.0)))
    with pytest.raises(RunFailure) as caught:
        execute_until(env, Horizon(until=10))
    assert env.failure is caught.value and env.now == 2.0
    recorder.close()
    trace = Trace.open(path)
    assert trace.outcome == "failed"
    assert [(event.t, event.payload["kind"]) for event in trace.events() if event.type == "run.failed"] == [
        (2.0, "deadlock")
    ]


def test_execute_until_does_not_return_a_drained_run_that_failed() -> None:
    """Review I3: the step that completes the last member of a finite population also reports a failure (the process
    calls :func:`fail` after completing it). ``execute_until`` raises the failure instead of returning ``drained``."""
    policy = FinitePopulation(arrivals=1, safety_limit=10)
    env = Environment()
    population = Population(env, policy)

    def job() -> Generator[simpy.Event, Any, None]:
        population.admit("job")
        yield env.timeout(2)
        population.complete("job")
        fail(env, "stalled", "after the last job", Diagnosis(time=float(env.now)))

    env.process(job())
    with pytest.raises(RunFailure) as caught:
        execute_until(env, policy)
    assert caught.value is env.failure and caught.value.message == "after the last job" and env.now == 2.0


def test_execute_until_raises_a_failure_rather_than_an_incomplete_population() -> None:
    """An event callback at 2 reports a failure and swallows it, with the population's member admitted and not
    completed and only the driver's events left in the queue: ``execute_until`` raises the failure, not the
    ``StoppingError`` of an incomplete population."""
    policy = FinitePopulation(arrivals=1, safety_limit=10)
    env = Environment()
    Population(env, policy).admit("job")

    def swallow(_: simpy.Event) -> None:
        try:
            fail(env, "stalled", "swallowed", Diagnosis(time=float(env.now)))
        except RunFailure:
            pass

    env.timeout(2).callbacks.append(swallow)
    with pytest.raises(RunFailure) as caught:
        execute_until(env, policy)
    assert caught.value is env.failure and caught.value.message == "swallowed" and env.now == 2.0


def test_a_failure_reported_in_an_event_callback_is_raised_by_its_step_once() -> None:
    """:func:`fail` called by a plain event callback (no process) reaches the step that runs it as the run's failure:
    the step raises it without reporting it again."""
    env = Environment()
    seen: list[RunFailed] = []
    env.bus.subscribe(seen.append, (RunFailed,))

    def refuse(_: simpy.Event) -> None:
        fail(env, "invalid_decision", "in a callback", Diagnosis(time=float(env.now)))

    env.timeout(1).callbacks.append(refuse)
    env.activate()
    with pytest.raises(RunFailure) as caught:
        env.step()
    assert caught.value is env.failure and len(seen) == 1


def test_a_failure_raised_directly_at_activation_is_reported_by_run() -> None:
    """A ``RunFailure`` raised without :func:`fail` outside any step (here by an activation initializer) is reported
    as it reaches run()."""
    env = Environment()
    seen: list[RunFailed] = []
    env.bus.subscribe(seen.append, (RunFailed,))

    def refuse() -> None:
        raise RunFailure("invalid_decision", "at activation", Diagnosis(time=0.0))

    env.on_activate(refuse)
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert caught.value is env.failure and [event.message for event in seen] == ["at activation"]


def test_a_failure_raised_directly_at_activation_is_reported_under_execute_until() -> None:
    """As under run(), a ``RunFailure`` raised without :func:`fail` by an activation initializer of a managed run is
    reported: the run's failure is set and ``run.failed`` emitted once."""
    env = Environment()
    seen: list[RunFailed] = []
    env.bus.subscribe(seen.append, (RunFailed,))

    def refuse() -> None:
        raise RunFailure("invalid_decision", "at activation", Diagnosis(time=0.0))

    env.on_activate(refuse)
    with pytest.raises(RunFailure) as caught:
        execute_until(env, Horizon(until=10))
    assert caught.value is env.failure and env._run_failed and [event.message for event in seen] == ["at activation"]


def test_a_failure_reported_while_a_model_is_built_stops_the_run() -> None:
    env = Environment()
    with pytest.raises(RunFailure) as caught, env._building():
        fail(env, "stalled", "during the build", Diagnosis(time=0.0))
    with pytest.raises(RunFailure) as again:
        env.run()
    assert again.value is caught.value


def test_fail_emits_run_failed() -> None:
    env = Environment()
    seen: list[Event] = []
    env.bus.subscribe(seen.append, (RunFailed,))
    diagnosis = full_diagnosis()

    def process() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(4)
        fail(env, "invalid_decision", "a vehicle was given two pallets", diagnosis)

    env.process(process())
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert caught.value.kind == "invalid_decision"
    assert len(seen) == 1
    event = seen[0]
    assert isinstance(event, RunFailed)
    assert event.t == 4.0
    assert event.kind == "invalid_decision"
    assert event.message == "a vehicle was given two pallets"
    assert event.diagnosis == freeze(diagnosis.to_dict())


def test_fail_builds_nothing_without_a_subscriber(monkeypatch: pytest.MonkeyPatch) -> None:
    env = Environment()
    calls: list[Diagnosis] = []
    to_dict = Diagnosis.to_dict

    def counting(self: Diagnosis) -> dict[str, Any]:
        calls.append(self)
        return to_dict(self)

    monkeypatch.setattr(Diagnosis, "to_dict", counting)
    with pytest.raises(RunFailure):
        fail(env, "stalled", "nothing moves", Diagnosis(time=0.0))
    assert calls == []


def test_diagnosis_to_dict_is_json_and_round_trips() -> None:
    diagnosis = full_diagnosis()
    data = diagnosis.to_dict()
    assert list(data) == sorted(data)
    assert json.loads(json.dumps(data)) == data
    assert data == {
        "decision": "assign pallet-1 to agv-1",
        "detail": {"note": "x", "passes": 3},
        "held": [["agv-1", ["segment-1", "segment-2"]], ["agv-2", ["segment-3"]]],
        "inputs": {"levels": {"agv-1": 0.5}, "pallets": ["pallet-1"]},
        "missions": ["mission-3"],
        "positions": ["rack-1/0", "rack-1/1"],
        "requested": [["agv-1", ["segment-3"]], ["agv-2", ["segment-1"]]],
        "rule": "a vehicle carries one pallet",
        "slot": "dispatch",
        "time": 12.5,
        "vehicles": ["agv-1", "agv-2"],
    }
    rebuilt = Diagnosis(
        time=data["time"],
        vehicles=tuple(data["vehicles"]),
        missions=tuple(data["missions"]),
        positions=tuple(data["positions"]),
        held=tuple((vehicle, tuple(resources)) for vehicle, resources in data["held"]),
        requested=tuple((vehicle, tuple(resources)) for vehicle, resources in data["requested"]),
        slot=data["slot"],
        inputs=freeze(data["inputs"]),  # ty: ignore[invalid-argument-type]
        decision=data["decision"],
        rule=data["rule"],
        detail=freeze(data["detail"]),  # ty: ignore[invalid-argument-type]
    )
    assert rebuilt == diagnosis


def test_an_empty_diagnosis_has_every_key() -> None:
    assert Diagnosis(time=1.0).to_dict() == {
        "decision": None,
        "detail": None,
        "held": [],
        "inputs": None,
        "missions": [],
        "positions": [],
        "requested": [],
        "rule": None,
        "slot": None,
        "time": 1.0,
        "vehicles": [],
    }


def test_diagnosis_maps_are_frozen_wire_values() -> None:
    diagnosis = Diagnosis(time=0.0, detail=FrozenMap({"b": 1, "a": (1, 2)}))
    assert isinstance(diagnosis.detail, FrozenMap)
    assert list(diagnosis.detail) == ["a", "b"]
    hash(diagnosis)
    with pytest.raises(TypeError, match="not a wire value"):
        Diagnosis(time=0.0, inputs=FrozenMap({"x": object()}))  # ty: ignore[invalid-argument-type]


def test_run_failure_rejects_an_unknown_kind() -> None:
    with pytest.raises(ValueError, match="'exploded'"):
        RunFailure("exploded", "boom", Diagnosis(time=0.0))  # ty: ignore[invalid-argument-type]


def test_run_failure_pickles() -> None:
    failure = RunFailure("battery_depleted", "agv-1 ran out", full_diagnosis())
    copy = pickle.loads(pickle.dumps(failure))
    assert (copy.kind, copy.message, copy.diagnosis) == (failure.kind, failure.message, failure.diagnosis)


def test_a_trace_recorder_reports_the_run_as_failed(tmp_path: Path) -> None:
    path = tmp_path / "failed.simtrace"
    env = Environment(seed=1)
    recorder = TraceRecorder(env, path)
    diagnosis = Diagnosis(time=3.0, vehicles=("agv-1",))

    def process() -> Generator[simpy.Event, Any, None]:
        yield env.timeout(3)
        fail(env, "battery_depleted", "agv-1 ran out", diagnosis)

    env.process(process())
    with pytest.raises(RunFailure):
        env.run(until=10)
    recorder.close()
    trace = Trace.open(path)
    assert trace.outcome == "failed"
    [event] = [event for event in trace.events() if event.type == "run.failed"]
    assert event.t == 3.0
    assert event.payload["kind"] == "battery_depleted"
    assert event.payload["diagnosis"] == freeze(diagnosis.to_dict())


def test_fail_marks_the_run_failed_when_stepping() -> None:
    env = Environment()
    env.activate()
    with pytest.raises(RunFailure):
        fail(env, "deadlock", "stuck", Diagnosis(time=0.0))
    assert env._run_failed


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"vehicles": (object(),)}, TypeError),
        ({"missions": "mission-1"}, TypeError),
        ({"positions": (1, 2)}, TypeError),
        ({"held": (("agv-1", (object(),)),)}, TypeError),
        ({"requested": (("agv-1", "segment-1"),)}, TypeError),
        ({"held": (("agv-1",),)}, TypeError),
        ({"slot": 3}, TypeError),
        ({"rule": b"rule"}, TypeError),
        ({"inputs": {"x": object()}}, TypeError),
        ({"detail": (1, 2)}, TypeError),
        ({"time": "noon"}, TypeError),
        ({"time": float("nan")}, ValueError),
    ],
)
def test_diagnosis_rejects_a_bad_field(fields: dict[str, Any], error: type[Exception]) -> None:
    arguments: dict[str, Any] = {"time": 0.0, **fields}
    with pytest.raises(error):
        Diagnosis(**arguments)


def test_a_bad_diagnosis_fails_the_same_with_or_without_a_subscriber() -> None:
    for subscribed in (False, True):
        env = Environment()
        if subscribed:
            env.bus.subscribe(lambda _: None, (RunFailed,))
        with pytest.raises(TypeError, match=r"Diagnosis\.vehicles"):
            fail(env, "deadlock", "m", Diagnosis(time=0.0, vehicles=(object(),)))  # ty: ignore[invalid-argument-type]
        assert not env._run_failed


def test_diagnosis_normalises_its_fields() -> None:
    class Id(str):
        pass

    diagnosis = Diagnosis(
        time=2,
        vehicles=[Id("agv-1")],  # ty: ignore[invalid-argument-type]
        held=[["agv-1", ["segment-1"]]],  # ty: ignore[invalid-argument-type]
        slot=Id("dispatch"),
    )
    assert diagnosis.time == 2.0 and type(diagnosis.time) is float
    assert diagnosis.vehicles == ("agv-1",) and type(diagnosis.vehicles[0]) is str
    assert diagnosis.held == (("agv-1", ("segment-1",)),)
    assert type(diagnosis.slot) is str
    assert json.loads(json.dumps(diagnosis.to_dict())) == diagnosis.to_dict()
