"""Runs in fresh worker processes, each bounded by the parent process (the plant benchmarks that run on Windows too).

``run_bounded(target, arguments, limits, jobs=)`` starts one process for each tuple of `arguments` with the ``spawn``
start method (the only one Windows has, so a target is a function of a module and its arguments and result are
picklable, and the script that calls it keeps its code to run under ``if __name__ == "__main__"``), at most `jobs` at
once, and yields a ``Finished`` for each in the order of `arguments`, as soon as it and those before it are done.

The limit is the parent's: the clock of a run starts when its process says that it has begun to call `target` (after
the interpreter started and the modules were imported) and stops it by ``Process.terminate`` (``SIGTERM``, or
``TerminateProcess`` on Windows) and then ``Process.kill``, whatever the process was doing, so no signal, ``SIGALRM``
or ``ITIMER_REAL`` is needed and the limit holds in code that does not return to the interpreter. A process that does
not say that it began within ``STARTUP`` seconds of its start is stopped as well, as a run that is cut. The runs of the
benchmarks start no processes of their own, so no process group is made; a child that did would have to be stopped by
its parent. Whatever a run was computing when it was stopped is lost: the status is ``cut`` and there is no value.

A process also bounds itself by its parent: a thread of the process waits on the parent's sentinel and ends the
process with ``os._exit`` when the parent is gone, so a parent that is killed (``SIGKILL``, or the end of a console on
Windows) leaves no run behind to go on, or to run for ever. The thread needs the interpreter's lock, so a target that
holds it for seconds on end in extension code ends later.
"""

from __future__ import annotations

import multiprocessing
import os
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from multiprocessing.connection import Connection, wait
from multiprocessing.process import BaseProcess
from typing import Any

STARTUP = 300.0
"""Seconds from the start of a process to its call of the target, after which a process that has not begun is cut."""

GRACE = 5.0
"""Seconds a process has to end after ``terminate`` before it is killed."""

DONE, CUT, RAISED, CRASHED = "done", "cut", "raised", "crashed"
"""The statuses of a run: the target returned, the limit ran out, the target raised, the process ended with none."""

BEGUN = "begun"
"""The first message of a process, sent before it calls the target."""


@dataclass(frozen=True)
class Finished:
    """The end of one run: its `status`; its `value` (the target's result for ``done``, the traceback text for
    ``raised``, a sentence for ``crashed``, ``None`` for ``cut``); and the `wall` seconds from the target's call (from
    the process's start when it never began) to the end."""

    status: str
    value: Any
    wall: float


def load_averages() -> tuple[float, ...]:
    """The load averages of the machine, or an empty tuple where it has none (Windows)."""
    getter = getattr(os, "getloadavg", None)
    return tuple(getter()) if getter is not None else ()


def _exit_with_parent() -> None:
    """Wait for the parent process to end, whatever the way, and then end this process at once."""
    parent = multiprocessing.parent_process()
    if parent is not None:
        wait([parent.sentinel])
        os._exit(1)


def _worker(target: Callable[..., Any], arguments: tuple[Any, ...], connection: Connection) -> None:
    """The body of a process: watch the parent, say that it began, then send the result or the traceback."""
    threading.Thread(target=_exit_with_parent, name="bounded-runs-parent-watch", daemon=True).start()
    try:
        connection.send((BEGUN, None))  # the parent starts the limit's clock on it
        try:
            value = target(*arguments)
        except BaseException:
            connection.send((RAISED, traceback.format_exc()))
        else:
            connection.send((DONE, value))
    finally:
        connection.close()


class _Child:
    """A process of a run and what its parent knows of it."""

    def __init__(self, context: Any, target: Callable[..., Any], arguments: tuple[Any, ...], limit: float) -> None:
        self.limit = limit
        self.receiver, sender = context.Pipe(duplex=False)
        self.process: BaseProcess = context.Process(target=_worker, args=(target, arguments, sender), daemon=False)
        self.spawned = time.perf_counter()
        self.process.start()
        sender.close()  # the parent's copy, so that the receiver sees the end of the pipe when the child's closes
        self.begun: float | None = None
        self.message: tuple[str, Any] | None = None

    @property
    def deadline(self) -> float:
        return self.spawned + STARTUP if self.begun is None else self.begun + self.limit

    def drain(self) -> None:
        """Read what the process has sent: the first message is ``BEGUN``, the next one is the result."""
        try:
            while self.receiver.poll():
                status, value = self.receiver.recv()
                if self.begun is None:
                    self.begun = time.perf_counter()
                else:
                    self.message = (status, value)
        except (EOFError, OSError):
            pass

    def stop(self) -> None:
        """Terminate the process, kill it when it does not end within ``GRACE`` s, and release what it holds."""
        process = self.process
        if process.is_alive():
            process.terminate()
            process.join(GRACE)
            if process.is_alive():
                process.kill()
        process.join()
        self.receiver.close()
        process.close()

    def finished(self, now: float) -> Finished | None:
        """The end of the run when it has one at `now`, after stopping its process; ``None`` while it goes on."""
        alive = self.process.is_alive()
        self.drain()
        begun = self.spawned if self.begun is None else self.begun
        if self.message is not None:
            status, value = self.message
        elif not alive:
            code = self.process.exitcode
            status, value = CRASHED, f"the worker process ended with no result (exit code {code})"
        elif now >= self.deadline:
            status, value = CUT, None
        else:
            return None
        self.stop()
        return Finished(status, value, now - begun)


def run_bounded(
    target: Callable[..., Any],
    arguments: Sequence[tuple[Any, ...]],
    limits: Sequence[float],
    *,
    jobs: int,
) -> Iterator[Finished]:
    """Run ``target(*arguments[i])`` in a fresh process, bounded by ``limits[i]`` seconds, and yield the runs' ends in
    the order of `arguments`. When the generator is closed or the caller raises, the processes still running are
    stopped."""
    if len(arguments) != len(limits):
        raise ValueError("arguments and limits must have the same length")
    if jobs < 1:
        raise ValueError(f"jobs must be at least 1, not {jobs}")
    context = multiprocessing.get_context("spawn")
    waiting = deque(range(len(arguments)))
    running: dict[int, _Child] = {}
    ended: dict[int, Finished] = {}
    following = 0
    try:
        while following < len(arguments):
            while waiting and len(running) < jobs:
                index = waiting.popleft()
                running[index] = _Child(context, target, arguments[index], limits[index])
            now = time.perf_counter()
            if running:
                timeout = max(0.0, min(child.deadline for child in running.values()) - now)
                wait(
                    [child.receiver for child in running.values()]
                    + [child.process.sentinel for child in running.values()],
                    timeout,
                )
            now = time.perf_counter()
            for index, child in list(running.items()):
                found = child.finished(now)
                if found is not None:
                    ended[index] = found
                    del running[index]
            while following in ended:
                yield ended.pop(following)
                following += 1
    finally:
        for child in running.values():
            child.stop()
