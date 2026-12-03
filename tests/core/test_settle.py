"""``Environment.at_settle``: callbacks that run once the events of an instant are processed (design W15, W35, §5.5)."""

from __future__ import annotations

import pytest
from simpy.core import EmptySchedule

from simulatte import RunFailure
from simulatte.environment import Environment
from simulatte.failures import Diagnosis, fail
from simulatte.stopping import Horizon, execute_until


def recorder(env: Environment, passes: list[float]) -> None:
    env.at_settle(lambda: passes.append(float(env.now)))


def test_one_pass_after_the_last_event_of_an_instant() -> None:
    env = Environment()
    passes: list[float] = []
    recorder(env, passes)
    for delay in (1, 1, 1, 2):
        env.timeout(delay)
    env.run()
    assert passes == [1.0, 2.0]


def test_none_between_events_of_the_same_instant() -> None:
    env = Environment()
    passes: list[tuple[float, int]] = []
    processed: list[float] = []
    env.at_settle(lambda: passes.append((float(env.now), len(processed))))
    for _ in range(3):
        env.timeout(1).callbacks.append(lambda _: processed.append(float(env.now)))
    env.run()
    assert passes == [(1.0, 3)]


def test_an_event_scheduled_now_by_a_pass_gets_another_pass() -> None:
    env = Environment()
    passes: list[float] = []
    fired: list[float] = []

    def callback() -> None:
        passes.append(float(env.now))
        if len(passes) == 1:
            env.timeout(0).callbacks.append(lambda _: fired.append(float(env.now)))

    env.at_settle(callback)
    env.timeout(1)
    env.run()
    assert fired == [1.0]
    assert passes == [1.0, 1.0]


def test_callbacks_run_in_registration_order() -> None:
    env = Environment()
    calls: list[str] = []
    for name in ("first", "second", "third"):
        env.at_settle(lambda name=name: calls.append(name))
    env.timeout(1)
    env.timeout(2)
    env.run()
    assert calls == ["first", "second", "third"] * 2


def test_no_callback_leaves_step_unshadowed() -> None:
    env = Environment()
    env.timeout(1)
    env.run()
    assert "step" not in env.__dict__


def test_the_first_callback_shadows_step() -> None:
    env = Environment()
    env.at_settle(lambda: None)
    shadow = env.__dict__["step"]
    env.at_settle(lambda: None)
    assert env.__dict__["step"] == shadow


def test_endless_settle_fails_as_stalled() -> None:
    env = Environment()
    env.at_settle(lambda: env.timeout(0))
    env.at_settle(lambda: None, describe=lambda: {"queue": 1, "names": ["a", "b"]})
    env.at_settle(lambda: None, describe=lambda: {"rounds": 7})
    env.timeout(0)
    with pytest.raises(RunFailure) as caught:
        env.run()
    failure = caught.value
    assert failure.kind == "stalled"
    assert failure.diagnosis.time == 0.0
    detail = failure.diagnosis.detail
    assert detail is not None
    assert detail["passes"] == 1001
    assert detail["queue"] == 1
    assert detail["names"] == ("a", "b")
    assert detail["rounds"] == 7
    assert env.now == 0.0
    assert env._run_failed


def test_a_failure_in_a_settle_callback_keeps_the_failed_step_installed() -> None:
    """The step state machine as a whole: a failure reported in a settle pass installs the failed step; a callback
    registered afterwards does not replace it, and every later step() or run() raises the same failure."""
    env = Environment()

    def refuse() -> None:
        fail(env, "invalid_decision", "a settle callback refused", Diagnosis(time=float(env.now)))

    env.at_settle(refuse)
    env.timeout(1)
    env.timeout(2)
    with pytest.raises(RunFailure) as caught:
        env.run()
    failed = env.__dict__["step"]
    env.at_settle(lambda: None)
    assert env.__dict__["step"] == failed
    for advance in (env.step, env.run):
        with pytest.raises(RunFailure) as again:
            advance()
        assert again.value is caught.value
    assert env.now == 1.0


def test_the_pass_count_wins_over_a_describe_key() -> None:
    env = Environment()
    env.settle_limit = 2
    env.at_settle(lambda: env.timeout(0), describe=lambda: {"passes": -1})
    env.timeout(0)
    with pytest.raises(RunFailure) as caught:
        env.run()
    detail = caught.value.diagnosis.detail
    assert detail is not None
    assert detail["passes"] == 3


def test_settle_limit_set_before_activation_is_honoured() -> None:
    env = Environment()
    assert env.settle_limit == 1000
    env.settle_limit = 3
    passes: list[float] = []

    def callback() -> None:
        passes.append(float(env.now))
        env.timeout(0)

    env.at_settle(callback)
    env.timeout(5)
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert passes == [5.0, 5.0, 5.0]
    assert caught.value.diagnosis.time == 5.0
    detail = caught.value.diagnosis.detail
    assert detail is not None
    assert detail["passes"] == 4


def test_settle_limit_cannot_change_after_activation() -> None:
    env = Environment()
    env.activate()
    with pytest.raises(RuntimeError, match="settle_limit"):
        env.settle_limit = 3
    assert env.settle_limit == 1000


@pytest.mark.parametrize("value", [0, -1, True, 2.5])
def test_settle_limit_must_be_a_positive_int(value: object) -> None:
    env = Environment()
    with pytest.raises((TypeError, ValueError)):
        env.settle_limit = value  # ty: ignore[invalid-assignment]


def test_the_count_resets_when_time_advances() -> None:
    env = Environment()
    env.settle_limit = 2
    passes: list[float] = []

    def callback() -> None:
        passes.append(float(env.now))
        if passes.count(float(env.now)) == 1:
            env.timeout(0)

    env.at_settle(callback)
    for delay in (1, 2, 3):
        env.timeout(delay)
    env.run()
    assert passes == [1.0, 1.0, 2.0, 2.0, 3.0, 3.0]


def test_a_pass_runs_when_the_queue_empties_and_run_returns_after_it() -> None:
    env = Environment()
    passes: list[tuple[float, int]] = []
    env.at_settle(lambda: passes.append((float(env.now), len(env._queue))))
    env.timeout(3)
    assert env.run() is None
    assert passes == [(3.0, 0)]
    assert env.now == 3.0


def test_a_pass_that_schedules_later_lets_time_advance() -> None:
    env = Environment()
    passes: list[float] = []

    def callback() -> None:
        passes.append(float(env.now))
        if env.now < 3:
            env.timeout(1)

    env.at_settle(callback)
    env.timeout(1)
    env.run()
    assert passes == [1.0, 2.0, 3.0]


def test_run_until_ends_before_a_pass_at_the_horizon() -> None:
    env = Environment()
    passes: list[float] = []
    recorder(env, passes)
    env.timeout(4)
    env.timeout(5)
    env.run(until=5)
    assert passes == [4.0]
    assert env.now == 5.0
    env.run(until=6)
    assert passes == [4.0, 5.0]


def test_manual_step_runs_passes() -> None:
    env = Environment()
    passes: list[float] = []
    recorder(env, passes)
    env.timeout(1)
    env.timeout(1)
    env.timeout(2)
    env.activate()
    env.step()
    assert passes == []
    env.step()
    assert passes == [1.0]
    env.step()
    assert passes == [1.0, 2.0]
    with pytest.raises(EmptySchedule):
        env.step()
    assert passes == [1.0, 2.0]


def test_registering_after_activation_is_allowed() -> None:
    env = Environment()
    passes: list[float] = []
    env.timeout(1)
    env.timeout(2)
    env.run(until=1.5)
    recorder(env, passes)
    env.run()
    assert passes == [1.5, 2.0]  # the stop event of run(until=1.5) is processed when the run continues


def test_a_callback_registered_during_a_pass_runs_in_that_pass() -> None:
    env = Environment()
    calls: list[str] = []

    def first() -> None:
        calls.append("first")
        if calls == ["first"]:
            env.at_settle(lambda: calls.append("added"))

    env.at_settle(first)
    env.timeout(1)
    env.run()
    assert calls == ["first", "added"]


def test_registering_during_a_model_build_keeps_step_blocked_then_settles() -> None:
    env = Environment()
    passes: list[float] = []
    with env._building():
        recorder(env, passes)
        env.timeout(1)
        with pytest.raises(RuntimeError, match="model build"):
            env.step()
    env.run()
    assert passes == [1.0]


def test_a_keyboard_interrupt_in_a_pass_pauses_the_run() -> None:
    env = Environment()

    def callback() -> None:
        raise KeyboardInterrupt

    env.at_settle(callback)
    env.timeout(1)
    env.run()
    assert env._interrupted
    assert not env._run_failed
    assert env.now == 1.0


def test_a_faulty_describe_does_not_replace_the_stalled_failure() -> None:
    class Unprintable(Exception):
        def __str__(self) -> str:
            raise RuntimeError("no message")

    def raises() -> dict[str, object]:
        raise KeyError("gone")

    def unprintable() -> dict[str, object]:
        raise Unprintable

    env = Environment()
    env.settle_limit = 1
    env.at_settle(lambda: env.timeout(0), describe=lambda: {"x": object()})
    env.at_settle(lambda: None, describe=raises)
    env.at_settle(lambda: None, describe=lambda: ["not", "a", "map"])
    env.at_settle(lambda: None, describe=unprintable)
    env.at_settle(lambda: None, describe=lambda: {"kept": 1})
    env.timeout(0)
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert caught.value.kind == "stalled"
    detail = caught.value.diagnosis.detail
    assert detail is not None
    assert detail["passes"] == 2
    assert detail["kept"] == 1
    errors = detail["describe_errors"]
    assert isinstance(errors, tuple)
    assert [(error["describe"], error["error"]) for error in errors] == [  # ty: ignore[not-subscriptable]
        (0, "TypeError"),
        (1, "KeyError"),
        (2, "TypeError"),
        (3, "Unprintable"),
    ]
    assert errors[1]["message"] == "'gone'"  # ty: ignore[not-subscriptable]
    assert errors[2]["message"] == "describe() returned tuple, not a map"  # ty: ignore[not-subscriptable]
    assert errors[3]["message"] == "<message unavailable>"  # ty: ignore[not-subscriptable]


@pytest.mark.parametrize(
    ("delays", "passes"),
    [
        ((4, 10), [4.0, 5.0]),  # nothing of the model at the horizon: the horizon event alone gives 5 a pass
        ((4, 5), [4.0]),  # a model event at the horizon: the run stops after the horizon event, before it
    ],
)
def test_passes_under_execute_until_with_a_horizon(delays: tuple[int, int], passes: list[float]) -> None:
    env = Environment()
    seen: list[float] = []
    recorder(env, seen)
    for delay in delays:
        env.timeout(delay)
    result = execute_until(env, Horizon(until=5))
    assert result.reason == "horizon"
    assert env.now == 5.0
    assert seen == passes
