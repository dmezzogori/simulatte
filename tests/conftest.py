"""Pytest fixtures for simulatte tests."""

from __future__ import annotations

import functools
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from simulatte.environment import Environment

os.environ.setdefault("MPLBACKEND", "Agg")  # A program that shows a plot opens no window and does not wait.


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "pause_coverage: run the test with coverage paused where that pays (see pytest_collection_modifyitems)",
    )
    config.addinivalue_line(
        "markers", "unchecked_bundles: do not build and check a layout bundle at every preparation (see check_bundles)"
    )
    config.addinivalue_line(
        "markers",
        "sampled_bundles(every): at the end of the test check the bundle of one prepared layout in every `every` "
        "instead of all of them (see check_bundles)",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Give the tests marked ``pause_coverage`` the ``no_cover`` mark of pytest-cov, where coverage is measuring and
    pausing it is safe and worth it.

    The marked tests are whole simulations whose lines the rest of the suite covers. Where coverage traces every line
    with a tracer (CPython 3.12 and 3.13) it costs a world run five times its time, so they run with coverage paused.
    From CPython 3.14 coverage measures with ``sys.monitoring``, which costs little, and pausing it does not work in a
    whole run: ``tests/execution/test_imports.py::test_import_time_declared_data_read_is_rejected`` runs the child's
    bootstrap in this process and leaves its audit hook traceable, and once it has, resuming the monitor from a test
    re-enters the monitor's own lock and hangs. There the tests are traced.

    The mark is added only when the ``_cov`` plugin of pytest-cov has a controller that is measuring. pytest-cov
    registers its ``no_cover`` wrapper whenever ``--cov`` is among the options, also under ``--no-cov``, where there is
    no controller to pause and a marked test would fail; under ``-p no:cov`` or ``-o addopts=`` there is no plugin.
    """
    if sys.version_info >= (3, 14):
        return
    plugin = config.pluginmanager.get_plugin("_cov")
    controller = getattr(plugin, "cov_controller", None)
    if controller is None or not controller.started:
        return
    for item in items:
        if item.get_closest_marker("pause_coverage") is not None:
            item.add_marker("no_cover")


@pytest.fixture
def env() -> Environment:
    """Fresh simulation environment for tests."""
    return Environment()


CHECKED: set[tuple[str, str, str]] = set()
"""The hashes of the bundles that `check_bundles` has checked in this process."""


@pytest.fixture(autouse=True)
def check_bundles(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Check every layout bundle the code builds, as the reader checks a saved one.

    Preparation does not build the bundle and the bundle does not validate itself: it is built on first read from data
    that preparation validated. In the tests, every bundle built on a read, and at the end of the test the bundle of
    every layout the test prepared (built again, without caching it on the result), must pass the checks of
    ``LayoutBundle.from_dict`` (every field), be equal to the bundle read back, and carry the hashes of its data
    (``LayoutBundle.check``). The auto layer that preparation takes without checking it against the schema must hold
    placements only and be the one a checked layer gives. A bundle with the hashes of one checked before is built and
    not checked again, since many tests prepare the same layout. Nothing is checked inside ``prepare()``, so an error
    that moved from preparation to the first read fails the test that expects it at ``prepare()``. Tests that count what
    preparation builds opt out with ``@pytest.mark.unchecked_bundles``. A seeded sweep that prepares hundreds of layouts
    of one family, where the check of all of them costs more than the sweep, keeps the check on a fixed sample with
    ``@pytest.mark.sampled_bundles(every=n)``: the bundle read in the course of the test is still checked in full, and
    at the end the layouts prepared 1st, ``n + 1``-th, ``2n + 1``-th, ... are.
    """
    if request.node.get_closest_marker("unchecked_bundles") is not None:
        yield
        return
    sample = request.node.get_closest_marker("sampled_bundles")
    every = 1 if sample is None else sample.kwargs["every"]
    from simulatte.layout import bundle as module
    from simulatte.layout.layers import FileLayer
    from simulatte.layout.layout import Layout

    build = module._build_bundle
    finalize = Layout._finalize
    prepared = []

    def checked(resolved):
        layers = resolved.values.bundle
        assert set(resolved.auto.data) == {"schema_version", "placements"}
        assert FileLayer(resolved.auto.data).data == layers.auto_layer
        built = build(resolved)
        hashes = (built.full_hash, built.physical_hash, built.layers_hash)
        if hashes in CHECKED:
            return built
        CHECKED.add(hashes)
        read = module.LayoutBundle.from_dict(built.to_dict())
        assert read == built
        read.check()
        return built

    def finalized(layout, coordinator):
        result = finalize(layout, coordinator)
        prepared.append(result)
        return result

    monkeypatch.setattr(module, "_build_bundle", checked)
    monkeypatch.setattr(Layout, "_finalize", finalized)
    yield
    for result in prepared[::every]:
        checked(result)


@pytest.fixture(scope="session")
def frozen_runtime(tmp_path_factory: pytest.TempPathFactory) -> Callable[[Path], object]:
    """Freezes the runtime package once in the session, outside any project."""
    from simulatte.execution.snapshot import freeze_runtime

    folder = tmp_path_factory.mktemp("runtime")
    return functools.cache(lambda package: freeze_runtime(package, folder))


@pytest.fixture(autouse=True)
def share_the_frozen_runtime(monkeypatch: pytest.MonkeyPatch, frozen_runtime: Callable[[Path], object]) -> None:
    """The coordinators of the tests share one frozen copy of the package: each has a project of its own and would copy,
    archive and check the package again."""
    monkeypatch.setattr(
        "simulatte.execution.coordinator.freeze_runtime", lambda package, project_root: frozen_runtime(package)
    )
