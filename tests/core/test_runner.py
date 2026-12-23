from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from simulatte.environment import Environment
from simulatte.runner import Runner
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

if TYPE_CHECKING:
    pass


class SimpleSystem:
    """A minimal system for testing Runner."""

    def __init__(self, env: Environment) -> None:
        self.env = env
        self.sf = ShopFloor(env=env)
        self.server = Server(env=env, capacity=1, shopfloor=self.sf)
        self.final_time: float | None = None

    def record_time(self) -> None:
        self.final_time = self.env.now


def simple_builder(env: Environment) -> SimpleSystem:
    return SimpleSystem(env=env)


def extract_time(system: SimpleSystem) -> float:
    return system.env.now


def extract_nothing(system: SimpleSystem) -> None:
    return None


def random_value_builder(env: Environment) -> tuple[Environment, float]:
    return (env, env.rng("test").random())


def extract_random_value(system: tuple[Environment, float]) -> float:
    return system[1]


def test_runner_sequential_single_seed() -> None:
    runner = Runner(
        builder=simple_builder,
        seeds=[42],
        parallel=False,
        extract_fn=extract_time,
    )

    results = runner.run(until=100.0)

    assert len(results) == 1
    assert results[0] == 100.0


def test_runner_sequential_multiple_seeds() -> None:
    runner = Runner(
        builder=simple_builder,
        seeds=[1, 2, 3],
        parallel=False,
        extract_fn=extract_time,
    )

    results = runner.run(until=50.0)

    assert len(results) == 3
    assert all(r == 50.0 for r in results)


def test_runner_extract_fn_called() -> None:
    call_count = 0

    def counting_extract(system: SimpleSystem) -> int:
        nonlocal call_count
        call_count += 1
        return call_count

    runner = Runner(
        builder=simple_builder,
        seeds=[1, 2, 3],
        parallel=False,
        extract_fn=counting_extract,
    )

    results = runner.run(until=10.0)

    assert results == [1, 2, 3]
    assert call_count == 3


@pytest.mark.parametrize("parallel", [False, True])
def test_runner_accepts_an_extract_fn_that_returns_none(parallel: bool) -> None:
    runner = Runner(builder=simple_builder, seeds=[1, 2], parallel=parallel, extract_fn=extract_nothing, n_jobs=1)

    assert runner.run(until=10.0) == [None, None]


def test_runner_seed_affects_random_state() -> None:
    def random_builder(env: Environment) -> tuple[Environment, float]:
        # Capture a value from a stream of the run's environment
        return (env, env.rng("test").random())

    def extract_random(system: tuple[Environment, float]) -> float:
        return system[1]

    runner = Runner(
        builder=random_builder,
        seeds=[42, 42],  # Same seed twice
        parallel=False,
        extract_fn=extract_random,
    )

    results = runner.run(until=1.0)

    # Same seed should produce same random value
    assert results[0] == results[1]


def test_runner_different_seeds_different_results() -> None:
    def random_builder(env: Environment) -> tuple[Environment, float]:
        return (env, env.rng("test").random())

    def extract_random(system: tuple[Environment, float]) -> float:
        return system[1]

    runner = Runner(
        builder=random_builder,
        seeds=[1, 2],  # Different seeds
        parallel=False,
        extract_fn=extract_random,
    )

    results = runner.run(until=1.0)

    # Different seeds should produce different random values
    assert results[0] != results[1]


def test_runner_parallel_smoke_test() -> None:
    """Basic smoke test for parallel execution."""
    runner = Runner(
        builder=simple_builder,
        seeds=[1, 2],
        parallel=True,
        extract_fn=extract_time,
        n_jobs=2,
    )

    results = runner.run(until=10.0)

    assert len(results) == 2
    assert all(r == 10.0 for r in results)


def test_runner_parallel_preserves_seed_order() -> None:
    import random

    from simulatte.rng import derive_seed

    seeds = [1, 2, 3, 4]
    runner = Runner(
        builder=random_value_builder,
        seeds=seeds,
        parallel=True,
        extract_fn=extract_random_value,
        n_jobs=2,
    )

    results = runner.run(until=1.0)

    # Each run's environment is seeded with its own seed: stream "test" is reproducible outside the Runner.
    assert results == [random.Random(derive_seed(seed, "test")).random() for seed in seeds]


def test_runner_parallel_with_n_jobs_none() -> None:
    """Parallel execution with default n_jobs."""
    runner = Runner(
        builder=simple_builder,
        seeds=[1],
        parallel=True,
        extract_fn=extract_time,
        n_jobs=None,
    )

    results = runner.run(until=5.0)

    assert len(results) == 1
    assert results[0] == 5.0


def test_runner_empty_seeds() -> None:
    runner = Runner(
        builder=simple_builder,
        seeds=[],
        parallel=False,
        extract_fn=extract_time,
    )

    results = runner.run(until=10.0)

    assert results == []


# =============================================================================
# Tests for logging integration
# =============================================================================


def test_runner_log_dir_creates_files(tmp_path: Path) -> None:
    """Runner should create per-simulation log files when log_dir is specified."""

    def logging_builder(env: Environment) -> SimpleSystem:
        system = SimpleSystem(env=env)
        env.info("Simulation started")
        return system

    runner = Runner(
        builder=logging_builder,
        seeds=[1, 2, 3],
        parallel=False,
        extract_fn=extract_time,
        log_dir=tmp_path,
    )

    runner.run(until=10.0)

    # Check that 3 log files were created
    log_files = list(tmp_path.glob("sim_*.log"))
    assert len(log_files) == 3

    # Check naming convention and that each run wrote to its own file
    expected_files = [
        tmp_path / "sim_0000_seed_1.log",
        tmp_path / "sim_0001_seed_2.log",
        tmp_path / "sim_0002_seed_3.log",
    ]
    for expected in expected_files:
        assert expected.read_text().splitlines() == ["0.0d 00:00:0.00 | INFO     | -            | Simulation started"]


def test_runner_log_dir_json(tmp_path: Path) -> None:
    """One JSON-lines file per simulation, at the runner's log level."""
    import json

    def logging_builder(env: Environment) -> SimpleSystem:
        system = SimpleSystem(env=env)
        env.debug("Building", component="Builder")
        env.info("Simulation started", component="Builder", seed=env.seed)
        return system

    runner = Runner(
        builder=logging_builder,
        seeds=[42, 7],
        parallel=False,
        extract_fn=extract_time,
        log_dir=tmp_path,
        log_format="json",
        log_level="DEBUG",
    )

    runner.run(until=10.0)

    for name, seed in (("sim_0000_seed_42.log", 42), ("sim_0001_seed_7.log", 7)):
        records = [json.loads(line) for line in (tmp_path / name).read_text().splitlines()]
        logs = [r for r in records if r["kind"] == "log"]
        assert [(r["level"], r["message"], r["component"]) for r in logs] == [
            ("DEBUG", "Building", "Builder"),
            ("INFO", "Simulation started", "Builder"),
        ]
        assert logs[1]["extra"] == {"seed": seed}
        assert all(r["kind"] in ("log", "domain") for r in records)


def test_runner_without_log_dir() -> None:
    """Runner should work without log_dir (logs to stderr)."""
    runner = Runner(
        builder=simple_builder,
        seeds=[1],
        parallel=False,
        extract_fn=extract_time,
        log_dir=None,
    )

    results = runner.run(until=10.0)
    assert len(results) == 1
    assert results[0] == 10.0


def test_runner_log_dir_creates_directory(tmp_path: Path) -> None:
    """Runner should create log_dir if it doesn't exist."""

    def logging_builder(env: Environment) -> SimpleSystem:
        system = SimpleSystem(env=env)
        env.info("Simulation started")
        return system

    nested_dir = tmp_path / "nested" / "logs"
    assert not nested_dir.exists()

    runner = Runner(
        builder=logging_builder,
        seeds=[1],
        parallel=False,
        extract_fn=extract_time,
        log_dir=nested_dir,
    )

    runner.run(until=10.0)

    assert nested_dir.exists()
    assert (nested_dir / "sim_0000_seed_1.log").exists()


def test_runner_rejects_out_of_range_seed() -> None:
    runner = Runner(builder=simple_builder, seeds=[2**63], extract_fn=extract_time, progress=False)
    with pytest.raises(ValueError, match="seed"):
        runner.run(until=1.0)
