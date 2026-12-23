"""Internal worker dispatch stays independent of optional Studio dependencies."""

from __future__ import annotations

import sys

import pytest

from simulatte import cli
from simulatte.execution.supervisor import Supervisor


def test_internal_worker_dispatch_without_web_imports(monkeypatch):
    monkeypatch.setitem(sys.modules, "starlette", None)
    monkeypatch.setitem(sys.modules, "uvicorn", None)
    monkeypatch.setattr(Supervisor, "run_stdio", lambda self: 7)
    assert cli.main(["_worker"]) == 7


def test_remote_worker_dispatch_passes_the_trusted_runtime_hash(monkeypatch, tmp_path):
    monkeypatch.setattr(Supervisor, "run_stdio", lambda self: self.cache.trusted_runtime_hash)
    assert cli.main(["_worker", "a" * 64, str(tmp_path), "uv"]) == "a" * 64
    with pytest.raises(ValueError):
        cli.main(["_worker", "not-a-hash", str(tmp_path), "uv"])
