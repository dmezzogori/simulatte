"""The limits of a benchmark's runs: the wall-clock limit of a run in this process, and the options that set limits.

:func:`wall_clock` uses ``SIGALRM``, so a script that calls it runs on POSIX only. ``bounded_runs.py`` bounds a run in a
process of its own instead, on every platform.
"""

from __future__ import annotations

import argparse
import signal
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any


class Cut(BaseException):
    """The wall-clock limit of a run ran out; a ``BaseException``, so that no ``except Exception`` of the code it
    interrupts catches it."""


@contextmanager
def wall_clock(limit: float) -> Iterator[None]:
    """Raise :class:`Cut` in the body when it has run for `limit` seconds. Afterwards the caller's ``SIGALRM`` handler
    is put back, and its timer, less the time the body took (at once if it ran out meanwhile)."""

    def cut(signum: int, frame: Any) -> None:
        raise Cut

    previous = signal.signal(signal.SIGALRM, cut)
    timer = signal.setitimer(signal.ITIMER_REAL, limit)
    started = time.perf_counter()
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL, max(timer[0] - (time.perf_counter() - started), 1e-6), timer[1])


def positive(text: str) -> float:
    """The type of an option that is a positive number; a limit of 0 would remove the bound."""
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError(f"must be positive, got {text}")
    return value


def up_to(most: int) -> Callable[[str], int]:
    """The type of an option that is a number of worker processes from 1 to `most`."""

    def jobs(text: str) -> int:
        value = int(text)
        if not 1 <= value <= most:
            raise argparse.ArgumentTypeError(f"1 to {most} worker processes, got {text}")
        return value

    return jobs
