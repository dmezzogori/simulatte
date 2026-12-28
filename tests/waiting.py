"""Waiting for what another thread, process or task does."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable


def until(predicate: Callable[[], object], timeout: float = 20) -> None:
    """Return once `predicate` holds, and fail if it does not within `timeout` seconds."""
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "condition not reached"
        time.sleep(0.01)


async def until_async(predicate: Callable[[], object], timeout: float = 20) -> None:
    """As `until`, leaving the event loop to the tasks that bring the condition about."""
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.01)
